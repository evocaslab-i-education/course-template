"""Names that progress is kept under: none vanishes from course.yaml without a word.

A learner's marks hang on `<course>/<slot>` (the slot is the id when none is written) and on the old
names in `aliases` and `moved`. The check compares course.yaml with the commit where this branch
left `origin/main`. It reads only what git already has here; with nothing to compare it says
nothing.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import yaml
from course_map import SLUG, Course, Courses, moved_names, parse_course
from course_moved import lost_moves, moved_problems
from course_sources import git_bytes

if TYPE_CHECKING:
    from pathlib import Path

MAIN = "origin/main"
GONE = (
    "gone from course.yaml; add it to the `aliases` of the block that took its place, "
    "to `moved` of the course if another course has it now, "
    "or to `retired` of the course if its progress may be lost"
)


def retired_names(course: Course) -> list[object]:
    """Return `retired` as it stands in the file; anything but a list has no names."""
    names = cast("object", course.get("retired", []))
    return cast("list[object]", names) if isinstance(names, list) else []


def kept_names(course: Course) -> set[str]:
    """Return the names that a mark of a learner still counts under."""
    return {
        name
        for block in course["blocks"]
        for name in [block.get("slot", block["id"]), *block.get("aliases", [])]
    }


def retired_problems(course: Course) -> list[str]:
    """Return what is wrong in `retired`: names of blocks that are gone, with their progress."""
    if not isinstance(cast("object", course.get("retired", [])), list):
        return ["course.yaml: retired is not a list of names"]
    used = kept_names(course) | {block["id"] for block in course["blocks"]}
    problems: list[str] = []
    for name in retired_names(course):
        if not isinstance(name, str) or not SLUG.match(name):
            problems.append(f"course.yaml: retired: not a lower-case slug: {name!r}")
        elif name in used:
            problems.append(f"course.yaml: retired name {name} is used by a block")
    return problems


def earlier(root: Path) -> Course | None:
    """Return course.yaml where this branch left `origin/main`, or None."""
    base = git_bytes(root, "merge-base", "HEAD", MAIN)
    if base is None:
        return None
    # `./`: the course may be a folder of a repository.
    text = git_bytes(root, "show", f"{base.decode().strip()}:./course.yaml")
    if text is None:
        return None
    try:
        return parse_course(text.decode("utf-8"))
    except (yaml.YAMLError, ValueError, TypeError, AttributeError):
        return None


def vanished(old: Course, course: Course) -> list[str]:
    """Return the names of an older course.yaml that this one no longer knows."""
    kept, ids = kept_names(course), {block["id"] for block in course["blocks"]}
    kept |= moved_names(course).keys()
    retired = {name for name in retired_names(course) if isinstance(name, str)}
    before = {name for name in retired_names(old) if isinstance(name, str)}
    marks = kept_names(old) | before | {name for name in moved_names(old) if "/" not in name}
    problems: list[str] = []
    for name in sorted((marks | {block["id"] for block in old["blocks"]}) - kept - retired):
        if name not in ids:
            problems.append(f"{name}: {GONE}")
        elif name in marks:
            problems.append(
                f"{name}: progress is kept under this name; keep it as the `slot` of a block"
            )
    names = {course["course"], *course.get("aliases", [])}
    problems += [
        f"course.yaml: the course was named {name}; add it to the `aliases` of the course"
        for name in dict.fromkeys([old["course"], *old.get("aliases", [])])
        if name not in names
    ]
    return problems


def name_problems(root: Path, courses: Courses) -> list[str]:
    """Return what is wrong in `retired` and `moved`, and the names that this branch lost."""
    course = courses[""]
    used = kept_names(course) | {block["id"] for block in course["blocks"]}
    retired = {name for name in retired_names(course) if isinstance(name, str)}
    problems = retired_problems(course) + moved_problems(courses, used, retired)
    old = earlier(root)
    if old is None:
        return problems
    try:
        return problems + vanished(old, course) + lost_moves(old, courses)
    except (KeyError, TypeError, AttributeError):
        # The old file was no course map: nothing to compare with.
        return problems
