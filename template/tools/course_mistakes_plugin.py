"""A pytest plugin: write down what each test of an exercise says about the answer in place.

course_mistakes.py copies this file beside nothing else and starts pytest with it, inside the
environment of the course: no import of another file of the tool here.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Generator

RESULTS = Path(os.environ["COURSE_MISTAKES"])
NUMBER = re.compile(r"test_exercise_(\d+)(?!\d)")


def said(error: BaseException, printed: str) -> str:
    """Return what the author of a test says: its message, its notes and what it printed.

    The message of a crash and the values that pytest shows after `assert` are not the author's.
    """
    own = isinstance(error, AssertionError | pytest.fail.Exception)
    message = re.split(r"^assert\b", str(error), maxsplit=1, flags=re.MULTILINE)[0] if own else ""
    return "\n".join([message, *getattr(error, "__notes__", []), printed])


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """Add one line per test, at once: an answer that never ends keeps the lines before it."""
    report = yield
    number = NUMBER.match(item.name)
    if number and (report.when == "call" or report.failed):
        block = item.path.relative_to(item.config.rootpath).parts[1]
        text = said(call.excinfo.value, report.capstdout) if call.excinfo else ""
        with RESULTS.open("a", encoding="utf-8") as out:
            _ = out.write(json.dumps([block, int(number[1]), report.passed, text]) + "\n")
    return report
