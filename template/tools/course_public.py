"""What a course and its lock call public, against the pins and against the network.

A wrong `visibility: public` puts texts of a private course on a site. Offline the word in the lock
is compared with the `course.yaml` at the pin, as far as this machine holds it. Only a visitor who
is not signed in can prove that a repository opens, so without the network that stays "not proven".
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from course_feedback import repository
from course_map import load_all
from course_sources import cached, dead_courses, denied, fetch

if TYPE_CHECKING:
    from pathlib import Path


class Claims(NamedTuple):
    """What came out of the comparison."""

    declared: int
    # Wrong; online also all that could not be proven.
    problems: list[str]
    # Neither right nor wrong as far as this machine knows.
    unproven: list[str]


def public_claims(root: Path, *, online: bool) -> Claims:
    """Compare what is declared public with the pins; online also open it as a visitor."""
    courses = load_all(root)
    own = courses[""].get("visibility") == "public"
    keys = [key for key, one in courses.items() if key and one.get("visibility") == "public"]
    problems: list[str] = []
    unproven: list[str] = []
    address = repository(root, courses[""])
    if own and not address:
        unproven.append("this course: course.yaml names no `repository`")
    for key in keys:
        found = fetch(key) if online else cached(key)
        if found is None:
            why = "cannot be read" if online else "is not on this machine"
            unproven.append(f"{key.partition('@')[0]}: its pin {why}")
        elif problem := denied(key, found):
            problems.append(problem)
    declared = len(keys) + own
    if online:
        return Claims(declared, problems + unproven + dead_courses(courses, address), [])
    if declared:
        unproven.append("that they open for a visitor: run `course.py public --online`")
    return Claims(declared, problems, unproven)
