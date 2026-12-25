"""Prove that every `(fix)` exercise still needs fixing: at least one of its tests fails.

The text of such an exercise cannot show whether it is solved, so this runs the course's tests,
also those marked as expected to fail (pytest `--runxfail`, cargo `--include-ignored`). A test
that did not run proves nothing: the exercise is refused then too.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path, PurePosixPath

from course_exercises import Exercise, exercise_tests, exercises
from course_map import load
from course_study import local_files

PYTEST = ["uv", "run", "pytest"]
CARGO = ["cargo", "test", "--locked"]
# A broken exercise may loop forever.
SECONDS = 600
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


def run(root: Path, arguments: list[str]) -> str:
    """Run the tests in the course folder and return what they print."""
    # The environment of this script is not the one of the course.
    environment = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
    try:
        done = subprocess.run(  # noqa: S603 - the course's own tests, no shell
            arguments,
            cwd=root,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return f"the tests ran longer than {SECONDS} s"
    except OSError as error:
        return f"cannot run {arguments[0]}: {error.strerror}"
    return done.stdout.decode("utf-8", errors="replace")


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
