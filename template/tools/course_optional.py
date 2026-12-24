"""Core and optional blocks (`importance`, `needed_by`), and the order of `requires` inside a path.

An optional block names the blocks that make it useful and when. That is a hint for the reader and
no order: only `requires` says what comes first.
"""

from __future__ import annotations

from typing import cast

from course_map import (
    Block,
    CoursePath,
    Courses,
    Moment,
    Node,
    all_refs,
    closure,
    find_block,
    identities,
    label,
    resolve,
)

CORE, OPTIONAL = "core", "optional"


def is_optional(block: Block) -> bool:
    """Say whether a block is optional; without the key it is core."""
    return block.get("importance", CORE) == OPTIONAL


def moments(block: Block) -> list[Moment]:
    """Return the entries of `needed_by` that have the right form.

    The check names the others in this course; in a linked course they are left out.
    """
    entries = cast("object", block.get("needed_by", []))
    found: list[Moment] = []
    for entry in cast("list[object]", entries) if isinstance(entries, list) else []:
        values = cast("dict[str, object]", entry) if isinstance(entry, dict) else {}
        name, when = values.get("block"), values.get("when")
        if isinstance(name, str) and isinstance(when, dict):
            texts = cast("dict[str, object]", when).items()
            told = {lang: text for lang, text in texts if isinstance(text, str)}
            found.append({"block": name, "when": told})
    return found


def form_problems(block: Block) -> list[str]:
    """Return the entries of `needed_by` that `moments` leaves out."""
    entries = cast("object", block.get("needed_by", []))
    if not isinstance(entries, list):
        return ["not a list of entries"]
    problems: list[str] = []
    for entry in cast("list[object]", entries):
        if not isinstance(entry, dict):
            problems.append(f"not an entry with `block` and `when`: {entry}")
            continue
        values = cast("dict[str, object]", entry)
        name = values.get("block")
        if not isinstance(name, str):
            problems.append(f"the block is not an id: {name}")
        elif not isinstance(values.get("when"), dict):
            problems.append(f"{name}: `when` is not a text per language")
    return problems


def needed(courses: Courses, node: Node) -> list[Node]:
    """Return all that a block requires, directly or through other blocks."""
    found: dict[Node, None] = {}
    todo = [node]
    while todo:
        current = todo.pop()
        for ref in cast("Block", find_block(courses, current))["requires"]:
            target = resolve(courses, current[0], ref)
            if target is not None and target not in found:
                found[target] = None
                todo.append(target)
    return list(found)


def deeper(courses: Courses, node: Node, lang: str) -> list[tuple[Node, str]]:
    """Return the optional blocks that this one makes useful, each with its reason.

    A shared block names only those of its course that this course reaches.
    """
    return [
        (other, entry["when"].get(lang, ""))
        for other in closure(courses, all_refs(courses[""]))
        if other[0] == node[0]
        for block in [cast("Block", find_block(courses, other))]
        if is_optional(block)
        for entry in moments(block)
        if resolve(courses, node[0], entry["block"]) == node
    ]


def mark_problems(courses: Courses) -> list[str]:
    """Return what is wrong in the marks, and the core blocks that require an optional one."""
    problems: list[str] = []
    for block in courses[""]["blocks"]:
        name = block["id"]
        importance = block.get("importance", CORE)
        # A tuple: a value from the file may be a list, which no set takes.
        if importance not in (CORE, OPTIONAL):
            problems.append(f"{name}: unknown importance {importance}")
        elif is_optional(block) and not block.get("needed_by"):
            problems.append(f"{name}: optional, but no needed_by")
        elif not is_optional(block) and "needed_by" in block:
            problems.append(f"{name}: needed_by is for an optional block")
        problems += moment_problems(courses, block)
    for node in closure(courses, all_refs(courses[""])):
        block = cast("Block", find_block(courses, node))
        targets = [resolve(courses, node[0], ref) for ref in block["requires"]]
        problems += [
            f"{label(courses, node)}: a core block requires the optional {label(courses, target)}"
            for target in targets
            if target is not None
            and not is_optional(block)
            and is_optional(cast("Block", find_block(courses, target)))
        ]
    return problems


def moment_problems(courses: Courses, block: Block) -> list[str]:
    """Return what is wrong in the `needed_by` of one block of this course."""
    problems = form_problems(block)
    seen: set[Node] = set()
    own = {item["id"] for item in courses[""]["blocks"]}
    required = needed(courses, ("", block["id"]))
    core = [n for n in required if not is_optional(cast("Block", find_block(courses, n)))]
    for entry in moments(block):
        name = entry["block"]
        node = ("", name)
        if name == block["id"]:
            problems.append("names itself")
        elif ":" in name or "/" in name:
            problems.append(f"{name} is not an id of this course")
        elif name not in own:
            problems.append(f"unknown block {name}")
        elif node in seen:
            problems.append(f"{name} stands twice")
        else:
            seen.add(node)
            done = {node, *needed(courses, node)}
            problems += [
                f"at {name} the learner has not done {label(courses, n)}, which it requires"
                for n in core
                if n not in done
            ]
            problems += [
                f"{name}: no when.{lang}"
                for lang in courses[""]["languages"]
                if not entry["when"].get(lang)
            ]
    return [f"{block['id']}: needed_by: {problem}" for problem in problems]


def path_order(courses: Courses, path: CoursePath) -> tuple[list[str], list[str]]:
    """Return (errors, warnings): a block before one it requires, and required blocks left out."""
    named = [resolve(courses, "", ref) for ref in path["blocks"]]
    listed = [node for node in named if node is not None]
    names = identities(courses, closure(courses, path["blocks"]))
    place = {names[node]: at for at, node in reversed(list(enumerate(listed)))}
    errors: list[str] = []
    absent: dict[str, None] = {}
    for node in dict.fromkeys(listed):
        for required in needed(courses, node):
            name = names[required]
            if name not in place:
                absent[name] = None
            elif place[name] > place[names[node]]:
                errors.append(f"{names[node]} stands before {name}, which it requires")
    # In the order of the steps: what comes first is named first.
    order = sorted(absent, key=lambda name: len(needed(courses, first_node(names, name))))
    warnings = [f"required, but not in it: {', '.join(order)}"] if order else []
    where = f"path {path['id']}"
    return [f"{where}: {text}" for text in errors], [f"{where}: {text}" for text in warnings]


def first_node(names: dict[Node, str], name: str) -> Node:
    """Return the first block with a name."""
    return next(node for node, shown in names.items() if shown == name)


def order_problems(courses: Courses) -> tuple[list[str], list[str]]:
    """Return the errors and warnings of all paths about the order of `requires`."""
    found = [path_order(courses, path) for path in courses[""]["paths"]]
    return [e for errors, _ in found for e in errors], [w for _, warns in found for w in warns]
