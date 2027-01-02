"""Blocks of a course that is not public yet: named like all others, without a link or its text.

One place says whether a course is public: `visibility: public` in its own `course.yaml` at the pin,
which the lock keeps. Nothing here asks the network; `course.py links` does, when somebody runs it.
"""

from __future__ import annotations

import html
from typing import TYPE_CHECKING, cast

from course_map import all_refs, closure, moved_names, resolve, source_key, words

if TYPE_CHECKING:
    from course_map import Course, Courses

# What pages show of a closed block, and what the order of study and learners' marks need.
SHOWN = frozenset(
    {
        "id",
        "aliases",
        "slot",
        "variant",
        "version",
        "title",
        "kind",
        "level",
        "status",
        "requires",
        "provides",
        "tags",
        "importance",
        "minutes",
    }
)


def block_anchor(title: str, url: str, lang: str, name: str = "") -> str:
    """Return a link to a block, both parts escaped; without an address the title and why.

    `name` is the class of the link. A link without `href` is only text, also for a keyboard.
    """
    kind = f' class="{name}"' if name else ""
    if url:
        return f'<a{kind} href="{html.escape(url)}">{html.escape(title)}</a>'
    note = html.escape(words("access", lang)["not_yet"])
    return f"<a{kind}>{html.escape(title)}</a> <small>({note})</small>"


def shown_sources(course: Course, sources: Courses) -> Courses:
    """Return the sources for the lock: of a closed one only the blocks that this course reaches.

    The lock may be public, and the rest of a closed course is not ours to show.
    """
    courses: Courses = {"": course, **sources}
    nodes = closure(courses, [*all_refs(course), *moved_names(course).values()])
    reached = set(nodes)
    held = {key for key, _ in nodes}
    found: Courses = {}
    for key, source in sources.items():
        if source.get("visibility") == "public":
            found[key] = source
            continue
        blocks = [block for block in source["blocks"] if (key, block["id"]) in reached]
        given = {skill for block in blocks for skill in block["provides"]}
        reduced: dict[str, object] = {
            **source,
            "blocks": [{k: v for k, v in block.items() if k in SHOWN} for block in blocks],
        }
        kept: dict[str, dict[str, object]] = {
            "skills": {k: v for k, v in source.get("skills", {}).items() if k in given},
            "moved": {
                old: target
                for old, target in moved_names(source).items()
                if resolve(courses, key, target) in reached
            },
            "uses": {k: v for k, v in source.get("uses", {}).items() if source_key(v) in held},
        }
        for part, value in kept.items():
            _ = reduced.pop(part, None)
            if value:
                reduced[part] = value
        found[key] = cast("Course", cast("object", reduced))
    # A source that only a closed course named is gone with that name.
    used: dict[str, None] = {}
    todo = [course]
    while todo:
        for entry in todo.pop().get("uses", {}).values():
            key = source_key(entry)
            if key in found and key not in used:
                used[key] = None
                todo.append(found[key])
    return {key: source for key, source in found.items() if key in used}
