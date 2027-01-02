#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Switch a course from its copy of the course tool to the pinned package (template/docs/engine.md).

    switch_engine.py COURSE --commit SHA     pin the archive of a pushed commit, with its hash
    switch_engine.py COURSE --archive FILE   a trial before the push: the archive stays in .engine/

It removes `tools/`, writes `course` and the alias `tools/course.py`, pins the package in
pyproject.toml (a Rust course gets one), changes the commands in the lessons and runs `uv lock`.
Nothing is committed.
"""

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from http.client import HTTPResponse

HERE = Path(__file__).resolve().parent.parent
NAME = "evocaslab-course-tool"
ARCHIVE = "https://github.com/evocaslab-i-education/course-template/archive/{commit}.zip"
OLD = re.compile(r"uv run (?:--quiet )?(?:--script )?tools/course\.py")
NEW = "uv run --script course"
TRIAL = ".engine/course-tool.zip"
MINIMAL = """[project]
name = "{name}"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = []

[dependency-groups]
dev = [
]

[tool.uv]
# A new release is used only after a week: a poisoned release is usually pulled within days.
exclude-newer = "7 days"
"""


class Args(argparse.Namespace):
    """The arguments, typed."""

    course: Path = Path()
    commit: str = ""
    archive: Path | None = None


def requirement(args: Args) -> str:
    """Return the line of the dependency; a pushed commit is pinned with the hash of its archive."""
    if args.archive:
        return NAME
    url = ARCHIVE.format(commit=args.commit)
    if not re.fullmatch("[0-9a-f]{40}", args.commit):
        message = "--commit takes the 40 characters of a commit"
        raise SystemExit(message)
    # The address is the constant above.
    with cast("HTTPResponse", urllib.request.urlopen(url, timeout=60)) as response:  # noqa: S310
        digest = hashlib.sha256(response.read()).hexdigest()
    return f"{NAME} @ {url}#sha256={digest}"


def pinned(course: Path, line: str, *, trial: bool) -> None:
    """Write the dependency into pyproject.toml, and drop what only the copy needed."""
    file = course / "pyproject.toml"
    text = file.read_text("utf-8") if file.is_file() else MINIMAL.format(name=course.name)
    if NAME in text:
        message = "pyproject.toml names the tool already"
        raise SystemExit(message)
    if "dev = [\n" not in text:
        message = "pyproject.toml has no `dev = [` group to add the tool to"
        raise SystemExit(message)
    text = text.replace(
        "dev = [\n", f'dev = [\n    # The course tool (docs/engine.md).\n    "{line}",\n', 1
    )
    text = re.sub(r'(?m)^(?:#[^\n]*\n)*(?:pythonpath|extraPaths) = \["tools"\]\n', "", text)
    if trial:
        text += f'\n[tool.uv.sources]\n{NAME} = {{ path = "{TRIAL}" }}\n'
    _ = file.write_text(text, "utf-8")


def ignored(course: Path, *lines: str) -> None:
    """Add to .gitignore what is not there."""
    file = course / ".gitignore"
    text = file.read_text("utf-8") if file.is_file() else ""
    new = [line for line in lines if line not in text.splitlines()]
    if new:
        _ = file.write_text(text + "".join(f"{line}\n" for line in new), "utf-8")


def lessons(course: Path) -> int:
    """Change the command in the lessons; return how many files changed."""
    count = 0
    for file in sorted((course / "blocks").rglob("*.md")):
        text = file.read_bytes().decode("utf-8")
        changed = OLD.sub(NEW, text)
        if changed != text:
            _ = file.write_bytes(changed.encode("utf-8"))
            count += 1
    return count


def main() -> int:
    """Switch one course."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    _ = parser.add_argument("course", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    _ = source.add_argument("--commit")
    _ = source.add_argument("--archive", type=Path)
    args = parser.parse_args(namespace=Args())
    course = args.course.resolve()
    if not (course / "course.yaml").is_file():
        message = f"{course}: no course.yaml"
        raise SystemExit(message)
    line = requirement(args)
    if args.archive:
        (course / TRIAL).parent.mkdir(exist_ok=True)
        _ = shutil.copyfile(args.archive, course / TRIAL)
    pinned(course, line, trial=bool(args.archive))
    ignored(course, ".venv/", ".engine/")
    packaged = {file.name for file in (HERE / "template" / "tools" / "course_words").glob("*.yaml")}
    if {file.name for file in (course / "tools" / "course_words").glob("*.yaml")} - packaged:
        message = "tools/course_words has a language of its own; the package does not read it yet"
        raise SystemExit(message)
    if (course / "tools").is_dir():
        shutil.rmtree(course / "tools")
    (course / "tools").mkdir()
    _ = shutil.copyfile(HERE / "engine" / "course_alias.py", course / "tools" / "course.py")
    _ = shutil.copyfile(HERE / "engine" / "course", course / "course")
    (course / "course").chmod(0o755)
    (course / "tools" / "course.py").chmod(0o755)
    changed = lessons(course)
    uv = shutil.which("uv") or "uv"
    _ = subprocess.run([uv, "lock", "--quiet"], cwd=course, check=True)  # noqa: S603
    print(
        f"switched: {course.name}; {changed} lesson files; now run `uv run --script course check`"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
