"""Prove that every `(fix)` exercise still needs fixing: at least one of its tests fails.

The text of such an exercise cannot show whether it is solved, so this runs the course's tests,
also those marked as expected to fail (pytest `--runxfail`, cargo `--include-ignored`). A test
that did not run proves nothing: the exercise is refused then too.
"""

from __future__ import annotations

import os
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager, suppress
from pathlib import Path, PurePosixPath
from typing import IO, TYPE_CHECKING

from course_exercises import Exercise, exercise_tests, exercises
from course_map import load
from course_study import local_files

if TYPE_CHECKING:
    from collections.abc import Generator

PYTEST = ["uv", "run", "pytest"]
CARGO = ["cargo", "test", "--locked"]
# A broken exercise may loop forever.
SECONDS = 600
# The end of the output is where pytest and cargo say what failed.
LONGEST_OUTPUT = 4_000_000
FAILED = {
    ".py": re.compile(r"^FAILED \S*::test_exercise_(\d+)(?!\d)", re.MULTILINE),
    ".rs": re.compile(r"^test (?:\S*::)?exercise_(\d+)(?!\d).*\.\.\. FAILED$", re.MULTILINE),
}


def command(block: Path, item: Exercise, files: dict[str, bytes]) -> list[str] | None:
    """Return the command that runs the exercise tests beside one exercise, or None."""
    suffix = PurePosixPath(item.file).suffix
    if suffix == ".py":
        tests = [str(block / name) for name in exercise_tests(files) if name.endswith(".py")]
        options = ["--runxfail", "-q", "-rf", "--color=no", "-p", "no:cacheprovider"]
        return [*PYTEST, *options, *tests] if tests else None
    for folder in PurePosixPath(item.file).parents:
        manifest = str(folder / "Cargo.toml")
        if manifest in files:
            options = ["--no-fail-fast", "--manifest-path", str(block / manifest)]
            return [*CARGO, *options, "--", "--include-ignored", "--color=never", "exercise_"]
    return None


def start(
    arguments: list[str], root: Path, environment: dict[str, str], output: IO[bytes]
) -> subprocess.Popen[bytes]:
    """Start the tests in a process group of their own, with nothing to type into.

    Ctrl+C then reaches only this tool, which ends the group: all it started, and nothing else.
    """
    windows = sys.platform == "win32"
    return subprocess.Popen(  # noqa: S603 - the course's own tests, no shell
        arguments,
        cwd=root,
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=output,
        stderr=subprocess.STDOUT,
        start_new_session=not windows,
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if windows else 0,
    )


def marked(token: str) -> list[int]:
    """Return the processes that carry this run's mark, wherever they went (Linux only).

    A program in a session of its own, or in a sandbox such as `bwrap`, left the group. It keeps
    the environment it was started with; a sandbox ends when the process that began it does.
    """
    wanted = f"{MARK}={token}".encode()
    found: list[int] = []
    for entry in Path("/proc").glob("[0-9]*"):
        with suppress(OSError):
            if wanted in (entry / "environ").read_bytes().split(b"\0"):
                found.append(int(entry.name))
    return found


def swept(token: str) -> None:
    """End what carries the mark; again, for what was started while the others were ended."""
    for _ in range(3):
        found = marked(token)
        if not found:
            return
        for process in found:
            with suppress(ProcessLookupError, PermissionError):
                os.kill(process, signal.SIGKILL)


def stop(process: subprocess.Popen[bytes]) -> None:
    """End what `start` started, also the processes that the tests left behind."""
    if sys.platform == "win32":
        # Windows has no signal for a group; `/T` follows the children of this one process.
        if process.poll() is None:
            _ = subprocess.run(  # noqa: S603 - our own process id
                ["taskkill", "/T", "/F", "/PID", str(process.pid)],  # noqa: S607 - part of Windows
                capture_output=True,
                check=False,
            )
    else:
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
    _ = process.wait()


# The variable that carries the mark of one run.
MARK = "COURSE_RUN"
# Reads until the pipe from this tool closes, then ends the group and what carries the mark.
GONE = f"""read -r _; kill -s KILL -- "-$1"
for f in $(grep -l -a -F "{MARK}=$2" /proc/[0-9]*/environ 2>/dev/null); do
  f=${{f#/proc/}}; kill -s KILL "${{f%/environ}}" 2>/dev/null
done"""


@contextmanager
def tied(process: subprocess.Popen[bytes], token: str) -> Generator[None]:
    """End the group also when this tool is killed or its terminal closes (Linux, macOS).

    The group is away from the terminal, so nothing else would end it. On Windows a closed
    console ends every process in it; a killed tool leaves a Python test to its own limit.
    """
    if sys.platform == "win32":
        yield
        return
    with subprocess.Popen(  # noqa: S603 - a fixed script and our own process id
        ["/bin/sh", "-c", GONE, "sh", str(process.pid), token],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as watcher:
        try:
            yield
        finally:
            watcher.kill()


def waited(process: subprocess.Popen[bytes], seconds: float) -> bool:
    """Say whether the process ended in time; in short steps, so that Ctrl+C is heard on Windows."""
    end = time.monotonic() + seconds
    # Not `wait(timeout=...)`: on Linux it may look only every 50 ms, which a learner waits for.
    while process.poll() is None:
        if time.monotonic() >= end:
            return False
        time.sleep(0.01)
    return True


def run(
    root: Path,
    arguments: list[str],
    *,
    seconds: float | None = None,
    environment: dict[str, str] | None = None,
) -> str:
    """Run the tests in the course folder and return what they print."""
    limit = seconds or SECONDS
    # The environment of this script is not the one of the course.
    kept = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
    token = secrets.token_hex(8)
    marked_env = kept | (environment or {}) | {MARK: token}
    # A file, not a pipe: a process that a test left behind cannot keep the tool waiting.
    with tempfile.TemporaryFile() as output:
        try:
            process = start(arguments, root, marked_env, output)
        except OSError as error:
            return f"cannot run {arguments[0]}: {error.strerror}"
        with tied(process, token):
            try:
                ended = waited(process, limit)
            finally:
                stop(process)
                swept(token)
        if not ended:
            return f"the tests ran longer than {limit:g} s"
        size = output.seek(0, os.SEEK_END)
        _ = output.seek(max(0, size - LONGEST_OUTPUT))
        return output.read().decode("utf-8", errors="replace").replace("\r\n", "\n")


def fix_problems(root: Path) -> tuple[list[str], int]:
    """Return what is wrong with the `(fix)` exercises of the course, and how many there are."""
    root = root.resolve()
    problems: list[str] = []
    total = 0
    for block in load(root)["blocks"]:
        folder = root / "blocks" / block["id"]
        files = local_files(root, block["id"])
        outputs: dict[tuple[str, ...], str] = {}
        for item in exercises(files)[0]:
            if not item.fix:
                continue
            total += 1
            name = f"{block['id']}: exercise {item.number} (fix)"
            arguments = command(folder, item, files)
            if arguments is None:
                problems.append(f"{name} has no tests to run")
                continue
            key = tuple(arguments)
            if key not in outputs:
                outputs[key] = run(root, arguments)
            failed = FAILED[PurePosixPath(item.file).suffix].findall(outputs[key])
            if item.number not in map(int, failed):
                tail = "\n".join(f"  {line}" for line in outputs[key].splitlines()[-8:])
                problems.append(f"{name}: none of its tests fails (solved, or not run)\n{tail}")
    return problems, total
