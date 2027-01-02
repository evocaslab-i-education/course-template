"""The time limit of `course.py check`, and what a learner reads when it stops a program.

One test of an exercise has `SECONDS`; a block that needs longer says `check_seconds:` in
course.yaml. Python: the limit is watched inside pytest (course_limit_plugin.py), so the line is
known and the time `uv` needs to prepare does not count. Rust: the build is done first, then the
run has the limit.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import NamedTuple

from course_fixes import run

SECONDS = 10
PLUGIN = "course_limit_plugin"
# What the plugin raises, what `faulthandler` writes, what `run` returns after its own limit.
MARK = re.compile(r"course-stop (long|printed) ([\d.]+)")
INPUT = "reading from stdin while output is captured"
RUN_STOPPED = re.compile(r"^the tests ran longer than ([\d.]+) s$")
FRAME = re.compile(r'^  File "([^"]+)", line (\d+) in ', re.MULTILINE)
EXERCISE = re.compile(r"test_exercise_(\d+)")


class Stopped(NamedTuple):
    """The whole run was ended: no test result is known."""

    # The exercise that did not end, 0 when it cannot be told.
    number: int
    file: str
    line: int
    seconds: float


def hard_stop(root: Path, report: str, seconds: float) -> Stopped | None:
    """Return where the program was when `faulthandler` ended the run, None when it did not."""
    before, found, after = report.partition("Timeout (")
    if not found:
        return None
    at = before.rpartition("at: ")[2].splitlines()
    exercise = EXERCISE.search(at[0]) if at else None
    blocks = root.resolve() / "blocks"
    # The newest call stands first.
    for frame in FRAME.finditer(after):
        path = Path(frame[1])
        if path.is_relative_to(blocks):
            file = path.relative_to(root.resolve()).as_posix()
            return Stopped(int(exercise[1]) if exercise else 0, file, int(frame[2]), seconds)
    return Stopped(int(exercise[1]) if exercise else 0, "", 0, seconds)


def run_limited(
    root: Path, suffix: str, arguments: list[str], seconds: float
) -> tuple[str, Stopped | None]:
    """Run the tests of exercises with the limit; return what they print and how they were ended."""
    if suffix != ".py":
        build = arguments[: arguments.index("--")] if "--" in arguments else arguments
        _ = run(root, [*(one for one in build if one != "--no-fail-fast"), "--no-run"])
        output = run(root, arguments, seconds=seconds)
        late = RUN_STOPPED.match(output)
        return output, Stopped(0, "", 0, seconds) if late else None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        # Alone in its folder: nothing else of the tool gets on the path of the course's tests.
        _ = shutil.copy(Path(__file__).with_name(f"{PLUGIN}.py"), folder)
        report = Path(folder) / "report"
        path = os.environ.get("PYTHONPATH")
        environment = {
            "PYTHONPATH": folder + (os.pathsep + path if path else ""),
            "COURSE_LIMIT": str(seconds),
            "COURSE_LIMIT_REPORT": str(report),
        }
        options = ["-p", PLUGIN, "--show-capture=no"]
        output = run(root, [*arguments, *options], environment=environment)
        told = report.read_text("utf-8", errors="replace") if report.exists() else ""
    return output, hard_stop(root, told, seconds)


def in_words(message: str, say: dict[str, str]) -> str:
    """Return a beginner's sentence for a stopped program, the message itself for any other."""
    mark = MARK.search(message)
    if mark:
        key = "too_long" if mark[1] == "long" else "too_much"
        return say[key].format(limit=mark[2])
    if INPUT in message:
        return say["waits"]
    return message
