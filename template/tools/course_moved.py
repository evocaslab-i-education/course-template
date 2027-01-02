"""The check of `moved`: old names of progress whose block went to another course, or came from one.

    moved:
      first: git:first-commit        # <block> of this course is now a block of a course in `uses`
      git-course/intro: start        # <course>/<block> of another course is now a block of this one

Nothing rewrites a learner's marks: `was_keys` of course_tree.py adds the old name to the earlier
names of the block, so every reader finds the marks where they are.
"""

from __future__ import annotations

from typing import cast

from course_map import (
    MOVED_NAME,
    MOVED_TO,
    Course,
    Courses,
    all_refs,
    closure,
    find_block,
    moved_names,
    resolve,
    source_key,
)
from course_tree import progress_key


def progress_now(courses: Courses) -> set[str]:
    """Return the names that the progress of this course's site is kept under."""
    found = [(node, find_block(courses, node)) for node in closure(courses, all_refs(courses[""]))]
    return {progress_key(courses[key], block) for (key, _), block in found if block}


def moved_on(courses: Courses, target: str) -> str | None:
    """Return why a target that names no block is wrong: the pinned course moved it too, or None."""
    key, ref, seen = "", target, set[tuple[str, str]]()
    while (key, ref) not in seen:
        seen.add((key, ref))
        node = resolve(courses, key, ref)
        if node:
            course = courses[node[0]]["course"]
            if course == courses[""]["course"]:
                return f"a loop: {target} moved back to this course"
            return f"{target} moved on to block {node[1]} of {course}; name that one"
        alias, _, name = ref.rpartition(":")
        source = courses[key].get("uses", {}).get(alias)
        if source and source_key(source) not in courses:
            return None
        key = source_key(source) if source else key
        onward = moved_names(courses[key]).get(name)
        if onward is None:
            return None
        ref = onward
    return f"a loop: {target} never ends at a block"


def target_problem(courses: Courses, old: str, target: object) -> str | None:
    """Return why the place where the marks of a name count now is wrong, or None."""
    course = courses[""]
    if not isinstance(target, str) or not MOVED_TO.fullmatch(target):
        return f"not `<alias>:<block>`: {target!r}"
    if ":" not in target and target in moved_names(course):
        return f"{target} is moved too; name the block where the marks count now"
    node = resolve(courses, "", target)
    if node is None:
        return moved_on(courses, target) or f"unknown block {target}"
    if "/" not in old and not node[0]:
        return f"{target} is a block of this course; add {old} to its `aliases`"
    return None


def moved_problems(courses: Courses, used: set[str], retired: set[str]) -> list[str]:
    """Return what is wrong in `moved`; `used` are the names of this course's blocks."""
    course = courses[""]
    entries = cast("object", course.get("moved", {}))
    if not isinstance(entries, dict):
        return ["course.yaml: moved is not a map of an old name to a block"]
    now = progress_now(courses)
    own = {course["course"], *course.get("aliases", [])}
    problems: list[str] = []
    for old, target in cast("dict[object, object]", entries).items():
        if not isinstance(old, str) or not MOVED_NAME.fullmatch(old):
            problems.append(f"moved: not `<block>` or `<course>/<block>`: {old!r}")
            continue
        scope, _, name = old.rpartition("/")
        if scope in own:
            problems.append(f"moved {old}: a name of this course; write only {name}")
        elif old in used | now:
            problems.append(f"moved name {old} is used by a block")
        elif old in retired:
            problems.append(f"{old} is both moved and retired")
        else:
            problem = target_problem(courses, old, target)
            problems += [f"moved {old}: {problem}"] if problem else []
    return [f"course.yaml: {problem}" for problem in problems]


def lost_moves(old: Course, courses: Courses) -> list[str]:
    """Return the names of other courses that an older course.yaml moved here and this one lost."""
    kept = moved_names(courses[""]).keys() | progress_now(courses)
    return [
        f"{name}: gone from `moved` of course.yaml; learners' marks need it"
        for name in sorted(moved_names(old).keys() - kept)
        if "/" in name
    ]
