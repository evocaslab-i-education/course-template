"""The front door of a public course: what a stranger needs before the first lesson makes sense.

Only what a machine can know: whether the steps are there and in which order, not whether they
read well.
The steps of going public, and this front door among them: docs/going-public.md.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from course_feedback import repository

if TYPE_CHECKING:
    from pathlib import Path

    from course_map import Course

# The check of an exercise: the last step of a learner's way in.
FIRST_CHECK = "course.py check"
# The gate of the authors: a learner does not need it to start.
GATE = "just check"
GUIDE = "docs/going-public.md"


def readme_warnings(root: Path) -> list[str]:
    """Return what the README lacks for a learner."""
    file = root / "README.md"
    text = file.read_text(encoding="utf-8") if file.is_file() else ""
    learner, found, _ = text.partition(FIRST_CHECK)
    warnings: list[str] = []
    if not found:
        warnings.append(f"README.md: no first passing check (`{FIRST_CHECK} <block>/1`)")
    if GATE in learner:
        warnings.append(f"README.md: `{GATE}` comes before the learner's steps")
    return warnings


def first_lesson_warnings(root: Path, course: Course) -> list[str]:
    """Return a warning when the first lesson with an exercise check names no way to the folder."""
    paths = course.get("paths")
    if not paths or not paths[0]["blocks"]:
        return []
    name = paths[0]["blocks"][0]
    name = name if ":" not in name else ""
    address = f"github.com/{repository(root, course)}"
    for lang in course["languages"]:
        file = root / "blocks" / name / f"{lang}.md"
        if not name or not file.is_file():
            continue
        text = file.read_text(encoding="utf-8")
        if FIRST_CHECK in text and address not in text and "git clone" not in text:
            return [f"blocks/{name}: the first lesson does not say how to get the course folder"]
    return []


def front_warnings(root: Path, course: Course) -> list[str]:
    """Return what a public course's front door lacks; a private course is not judged."""
    if course.get("visibility") != "public":
        return []
    warnings = readme_warnings(root) + first_lesson_warnings(root, course)
    if not course.get("feedback_email"):
        warnings.append("course.yaml: no feedback_email, so only a GitHub account can report")
    return [f"{warning} ({GUIDE})" for warning in warnings]
