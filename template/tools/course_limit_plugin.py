"""A pytest plugin of `course.py check`: a test that does not end is stopped where it is.

course_limit.py loads it with `-p`; `just test` does not. COURSE_LIMIT holds the seconds of one test
(or of reading one file), COURSE_LIMIT_REPORT a file for what cannot be told through pytest.

A Python loop gets an exception at its limit, so pytest names the line and checks the other
exercises. A wait inside C code (`time.sleep`, `sum(count())`) cannot be reached so: a moment later
`faulthandler` writes where it was and ends the process. Both work on Linux, macOS and Windows.
"""

from __future__ import annotations

import ctypes
import faulthandler
import os
import re
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, TextIO, cast, final, override

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterable

SECONDS = float(os.environ.get("COURSE_LIMIT", "10"))
# What a loop has time to do with its exception before the process is ended.
GRACE = 3.0
# Characters one test may print.
PRINTED = 1_000_000
EXERCISE = re.compile(r"test_exercise_(\d+)")
# The exercises that were already stopped: their other tests would only wait again.
STOPPED: set[tuple[Path, str]] = set()


class TooLong(BaseException):
    """Not an `Exception`, so that `except Exception` in the code of a learner does not keep it."""

    @override
    def __str__(self) -> str:
        """Return what course_limit.py looks for."""
        return f"course-stop long {SECONDS:g}"


class TooMuch(BaseException):
    """The test printed more than `PRINTED` characters."""

    @override
    def __str__(self) -> str:
        """Return what course_limit.py looks for."""
        return f"course-stop printed {PRINTED}"


@final
class Counted:
    """A stream that stops the test after `PRINTED` characters; the rest is the stream's own."""

    def __init__(self, stream: TextIO, left: list[int]) -> None:
        """Count into `left`, which stdout and stderr share."""
        self.stream = stream
        self.left = left

    def write(self, text: str) -> int:
        """Write, or stop the test."""
        self.left[0] -= len(text)
        if self.left[0] < 0:
            raise TooMuch
        return self.stream.write(text)

    def writelines(self, lines: Iterable[str]) -> None:
        """Count these too."""
        for line in lines:
            _ = self.write(line)

    def __getattr__(self, name: str) -> object:
        """Give everything else from the stream itself."""
        return cast("object", getattr(self.stream, name))


def interrupt(thread: int, error: type[BaseException] | None) -> None:
    """Raise `error` in a thread at its next step; None takes it back."""
    given = ctypes.py_object(error) if error else None
    call = cast("Callable[[object, object], int]", ctypes.pythonapi.PyThreadState_SetAsyncExc)
    _ = call(ctypes.c_ulong(thread), given)


@contextmanager
def watched(what: str) -> Generator[None]:
    """Stop what runs inside after `SECONDS`."""
    path = os.environ.get("COURSE_LIMIT_REPORT")
    if not path:
        yield
        return
    thread = threading.get_ident()
    lock = threading.Lock()
    over = False

    def stop() -> None:
        with lock:
            if not over:
                interrupt(thread, TooLong)

    with Path(path).open("a", encoding="utf-8") as report:
        _ = report.write(f"at: {what}\n")
        report.flush()
        timer = threading.Timer(SECONDS, stop)
        timer.daemon = True
        faulthandler.dump_traceback_later(SECONDS + GRACE, exit=True, file=report)
        timer.start()
        try:
            yield
        finally:
            with lock:
                over = True
            timer.cancel()
            faulthandler.cancel_dump_traceback_later()


def of_exercise(item: pytest.Item) -> tuple[Path, str]:
    """Return which exercise a test belongs to."""
    found = EXERCISE.search(item.name)
    return item.path, found[1] if found else item.name


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector: pytest.Collector) -> Generator[None, object, object]:
    """Watch the reading of a test file: it runs the code that stands outside of functions."""
    with watched(collector.nodeid):
        return (yield)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_setup(item: pytest.Item) -> Generator[None]:
    """Watch the preparation of a test; skip it when its exercise was already stopped."""
    if of_exercise(item) in STOPPED:
        _ = pytest.skip("an earlier test of this exercise did not end")
    with watched(item.nodeid):
        yield


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Generator[None]:
    """Watch the time and the output of a test."""
    streams = sys.stdout, sys.stderr
    left = [PRINTED]
    sys.stdout = cast("TextIO", cast("object", Counted(streams[0], left)))
    sys.stderr = cast("TextIO", cast("object", Counted(streams[1], left)))
    try:
        with watched(item.nodeid):
            yield
    except (TooLong, TooMuch):
        STOPPED.add(of_exercise(item))
        raise
    finally:
        sys.stdout, sys.stderr = streams
