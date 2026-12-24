"""A topic that comes back: a later block names the earlier one that it `deepens`, and what it `adds`.

The earlier block teaches enough to use the topic; what the later one adds is what the earlier one
left out on purpose, so both pages say it from the same sentence.
"""

from __future__ import annotations

from typing import cast

from course_map import (
    Block,
    Courses,
    Node,
    Round,
    all_refs,
    closure,
    find_block,
    identities,
    resolve,
)
from course_optional import needed


def deepened(block: Block) -> Round | None:
    """Return `deepens` when it has the right form; the check names another form in this course."""
    entry = cast("object", block.get("deepens"))
    values = cast("dict[str, object]", entry) if isinstance(entry, dict) else {}
    name, adds = values.get("block"), values.get("adds")
    if not isinstance(name, str) or not isinstance(adds, dict):
        return None
    texts = cast("dict[str, object]", adds).items()
    return {"block": name, "adds": {lang: text for lang, text in texts if isinstance(text, str)}}


def earlier(courses: Courses, node: Node, lang: str) -> tuple[Node, str] | None:
    """Return the block that this one deepens and what this one adds."""
    entry = deepened(cast("Block", find_block(courses, node)))
    target = resolve(courses, node[0], entry["block"]) if entry else None
    if entry is None or target is None or target[0] != node[0]:
        return None
    return target, entry["adds"].get(lang, "")


def later(courses: Courses, node: Node, lang: str) -> list[tuple[Node, str]]:
    """Return the blocks that deepen this one, each with what it adds."""
    return [
        (other, found[1])
        for other in closure(courses, all_refs(courses[""]))
        if (found := earlier(courses, other, lang)) and found[0] == node
    ]


def round_problems(courses: Courses) -> list[str]:
    """Return what is wrong in the `deepens` of the blocks of this course."""
    course = courses[""]
    own = {block["id"] for block in course["blocks"]}
    problems: list[str] = []
    for block in course["blocks"]:
        if "deepens" not in block:
            continue
        where = f"{block['id']}: deepens"
        entry = deepened(block)
        if entry is None:
            problems.append(f"{where}: not an entry with `block` and `adds` (a text per language)")
            continue
        name = entry["block"]
        if name == block["id"]:
            problems.append(f"{where}: names itself")
        elif ":" in name or "/" in name:
            problems.append(f"{where}: {name} is not an id of this course")
        elif name not in own:
            problems.append(f"{where}: unknown block {name}")
        elif ("", name) not in needed(courses, ("", block["id"])):
            # `requires` keeps the order of every path, so the later round cannot come first.
            problems.append(f"{where}: {name} is not required, directly or through another block")
        problems += [
            f"{where}: {name}: no adds.{lang}"
            for lang in course["languages"]
            if not entry["adds"].get(lang)
        ]
    return problems


def gap_warnings(courses: Courses) -> list[str]:
    """Return the places in the paths where a topic comes back with nothing in between."""
    warnings: list[str] = []
    for path in courses[""]["paths"]:
        named = [resolve(courses, "", ref) for ref in path["blocks"]]
        listed = [node for node in named if node is not None]
        names = identities(courses, closure(courses, path["blocks"]))
        for before, node in zip(listed, listed[1:], strict=False):
            found = earlier(courses, node, "")
            if found and found[0] == before:
                warnings.append(
                    f"path {path['id']}: {names[node]} deepens {names[before]} right after it;"
                    " put another block between them"
                )
    return warnings
