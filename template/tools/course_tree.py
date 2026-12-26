"""The technology tree of a course: its blocks and all they require, also in linked courses.

`tree.json` is the data; the page is a list by steps that needs no script, with a drawing above it.
The file is a contract for programs that host a course: see `docs/tree-format.md` of the course
template.
"""

from __future__ import annotations

import html
import textwrap
from typing import TYPE_CHECKING, NamedTuple, NotRequired, TypedDict, cast

from course_changes import changes_of, updated_badge
from course_closed import block_anchor
from course_map import (
    Block,
    Change,
    Course,
    Courses,
    Moment,
    Node,
    all_refs,
    closure,
    find_block,
    identities,
    moved_names,
    resolve,
    skill_titles,
    words,
)
from course_markdown import sentence_html
from course_optional import CORE, OPTIONAL, is_optional, moments

if TYPE_CHECKING:
    from collections.abc import Callable

TREE_FORMAT = "course-tree/1"
# The most characters of `author` and `version`.
LABEL = 100
# The version of the course tool; a test keeps it equal to the `version` of the template's package.
TOOL_VERSION = "0.1.0"
# The drawing, in pixels.
BOX_WIDTH, BOX_HEIGHT, GAP_X, GAP_Y, MARGIN = 158, 64, 14, 44, 12
TITLE_WIDTH, TITLE_LINES = 16, 2
# Passes that move each box towards the boxes it is joined to, so that fewer lines cross.
SWEEPS = 4


class TreeNode(TypedDict):
    """One block of the tree."""

    id: str
    # What progress attaches to: `<course>/<slot>`, the same in every course that uses the block.
    progress: str
    # The names it had before (`aliases`): a done mark under them counts.
    was: list[str]
    course: str
    title: dict[str, str]
    kind: str
    # The `version` of the block, 1 when it names none.
    version: int
    # What its versions changed, the newest first.
    changes: list[Change]
    level: int
    status: str
    step: int
    requires: list[str]
    importance: str
    # The blocks that make an optional one useful, by their id here; a hint, no order.
    needed_by: list[Moment]
    provides: list[str]
    # Empty for a block of a course that is not public yet.
    url: dict[str, str]


class TreePath(TypedDict):
    """A path of this course: blocks in the order of study."""

    id: str
    title: dict[str, str]
    # The `id` of nodes.
    blocks: list[str]


class Release(TypedDict, total=False):
    """Who wrote the course and which release this is, one line each; left out when unknown."""

    author: str
    version: str


class Tree(TypedDict):
    """The file tree.json."""

    format: str
    course: str
    # The keys of `Release`.
    author: NotRequired[str]
    version: NotRequired[str]
    tool: str
    # The commit of the course that the site was built from; None when that is not known for sure.
    commit: str | None
    paths: list[TreePath]
    # The names of the skills in `provides`, per language.
    skills: dict[str, dict[str, str]]
    nodes: list[TreeNode]


class Place(NamedTuple):
    """The top left corner of a box in the drawing."""

    x: float
    y: float


class About(NamedTuple):
    """What the panel of a chosen block says beside the tree's own data."""

    goal: str
    time: str


def progress_key(course: Course, block: Block) -> str:
    """Return the name that the progress of a block is kept under."""
    return f"{course['course']}/{block.get('slot', block['id'])}"


def old_keys(course: Course, block: Block) -> list[str]:
    """Return the names that the progress of a block may be kept under from before a rename."""
    courses = [course["course"], *course.get("aliases", [])]
    blocks = [block.get("slot", block["id"]), *block.get("aliases", [])]
    keys = dict.fromkeys(f"{c}/{b}" for c in courses for b in blocks)
    return [key for key in keys if key != progress_key(course, block)]


def was_keys(courses: Courses, node: Node) -> list[str]:
    """Return every earlier name of a block's progress: of a rename, and of a move (`moved`).

    A course in `uses` gives up only names of its own; it cannot claim those of a third one.
    """
    course, block = courses[node[0]], cast("Block", find_block(courses, node))
    now, keys = progress_key(course, block), old_keys(course, block)
    for key, source in courses.items():
        for old, target in moved_names(source).items():
            foreign = "/" in old
            found = None if key and foreign else resolve(courses, key, target)
            if found is None:
                continue
            there = cast("Block", find_block(courses, found))
            if progress_key(courses[found[0]], there) != now:
                continue
            names = [source["course"], *source.get("aliases", [])]
            keys += [old] if foreign else [f"{name}/{old}" for name in names]
    return [key for key in dict.fromkeys(keys) if key != now]


def steps(requires: dict[str, list[str]]) -> dict[str, int]:
    """Return the step of each block: 1 without requirements, else one more than the last needed."""
    found: dict[str, int] = {}

    def step(name: str, trail: frozenset[str]) -> int:
        if name in trail:
            message = f"tree: cyclic requires at {name}"
            raise SystemExit(message)
        if name not in found:
            found[name] = 1 + max((step(n, trail | {name}) for n in requires[name]), default=0)
        return found[name]

    for name in requires:
        _ = step(name, frozenset())
    return found


def release(course: Course, commit: str | None) -> Release:
    """Return `author` and `version`: a learning system that reads a course elsewhere shows them.

    A course without a `version` of its own is named by its commit.
    """
    found: Release = {}
    author = " ".join(course.get("authors", "").split())[:LABEL]
    version = " ".join((course.get("version") or (commit or "")[:12]).split())[:LABEL]
    if author:
        found["author"] = author
    if version:
        found["version"] = version
    return found


def tree_data(courses: Courses, url: Callable[[Node, str], str], commit: str | None = None) -> Tree:
    """Return the tree of a course; `url` gives the page of a block in a language."""
    nodes = closure(courses, all_refs(courses[""]))
    names = identities(courses, nodes)
    requires: dict[str, list[str]] = {}
    shown: dict[str, Node] = {}
    # This course's own version of a block stands for all its versions.
    for node in sorted(nodes, key=lambda item: bool(item[0])):
        name = names[node]
        if name in shown:
            continue
        shown[name] = node
        block = cast("Block", find_block(courses, node))
        targets = [resolve(courses, node[0], ref) for ref in block["requires"]]
        requires[name] = list(dict.fromkeys(names[t] for t in targets if t in names))
    order = steps(requires)

    def shown_moments(node: Node) -> list[Moment]:
        """Return the moments of an optional block that this tree shows."""
        block = cast("Block", find_block(courses, node))
        entries = moments(block) if is_optional(block) else []
        found = [(resolve(courses, node[0], entry["block"]), entry["when"]) for entry in entries]
        return [{"block": names[n], "when": when} for n, when in found if n in names]

    languages = courses[""]["languages"]
    paths: list[TreePath] = []
    for path in courses[""]["paths"]:
        found = [resolve(courses, "", ref) for ref in path["blocks"]]
        paths.append(
            {
                "id": path["id"],
                "title": {lang: path["title"].get(lang, path["id"]) for lang in languages},
                "blocks": list(dict.fromkeys(names[node] for node in found if node in names)),
            }
        )
    tree: Tree = {
        "format": TREE_FORMAT,
        "course": courses[""]["course"],
        "tool": TOOL_VERSION,
        "commit": commit,
        "paths": paths,
        "skills": {},
        "nodes": [],
        **release(courses[""], commit),
    }
    for name in sorted(shown, key=lambda item: order[item]):
        node = shown[name]
        course, block = courses[node[0]], cast("Block", find_block(courses, node))
        for lang in languages:
            names_here = skill_titles(course, block, lang)
            for skill, title in zip(block["provides"], names_here, strict=True):
                tree["skills"].setdefault(skill, {})[lang] = title
        tree["nodes"].append(
            {
                "id": name,
                "progress": progress_key(course, block),
                "was": was_keys(courses, node),
                "course": course["course"],
                "title": {lang: block["title"].get(lang, block["id"]) for lang in languages},
                "kind": block["kind"],
                "version": block.get("version", 1),
                "changes": changes_of(block),
                "level": block["level"],
                "status": block["status"],
                "step": order[name],
                "requires": requires[name],
                "importance": OPTIONAL if is_optional(block) else CORE,
                "needed_by": shown_moments(node),
                "provides": block["provides"],
                "url": {lang: page for lang in languages if (page := url(node, lang))},
            }
        )
    return tree


def node_link(node: TreeNode, lang: str, name: str = "") -> str:
    """Return a link to a block from the root of the site, or its title when it has no page."""
    return block_anchor(node["title"][lang], node["url"].get(lang, ""), lang, name)


def box_url(node: TreeNode, lang: str) -> str:
    """Return where a box of the drawing leads: a block without a page to its line in the list."""
    return node["url"].get(lang) or f"tree.{lang}.html#block-{node['id']}"


def layout(tree: Tree) -> dict[str, Place]:
    """Place the boxes: one row per step, each box near the ones it is joined to."""
    rows: dict[int, list[str]] = {}
    for node in tree["nodes"]:
        rows.setdefault(node["step"], []).append(node["id"])
    joined: dict[str, set[str]] = {node["id"]: set(node["requires"]) for node in tree["nodes"]}
    for node in tree["nodes"]:
        for name in node["requires"]:
            joined[name].add(node["id"])
        for moment in node["needed_by"]:
            joined[moment["block"]].add(node["id"])
            joined[node["id"]].add(moment["block"])
    widest = max(map(len, rows.values()), default=0)

    def centred(names: list[str]) -> dict[str, float]:
        return {name: (widest - len(names)) / 2 + i for i, name in enumerate(names)}

    column = {name: at for names in rows.values() for name, at in centred(names).items()}
    for _ in range(SWEEPS):
        for step, names in rows.items():
            middle = {
                name: sum(column[other] for other in joined[name]) / len(joined[name])
                if joined[name]
                else column[name]
                for name in names
            }
            rows[step] = sorted(names, key=lambda name: middle[name])
            column.update(centred(rows[step]))
    return {
        name: Place(
            MARGIN + column[name] * (BOX_WIDTH + GAP_X), MARGIN + (step - 1) * (BOX_HEIGHT + GAP_Y)
        )
        for step, names in rows.items()
        for name in names
    }


def ends(start: TreeNode, end: TreeNode) -> str:
    """Return the blocks that a line joins as attributes for the script."""
    return (
        f' data-block-from="{html.escape(start["progress"])}"'
        f' data-block-to="{html.escape(end["progress"])}"'
    )


def useful_line(start: Place, end: Place) -> str:
    """Return the dashed line from a block to an optional one that it makes useful.

    An optional box may stand below, beside or above the block that makes it useful. The line keeps
    to the right of the middle, where the solid ones are.
    """
    x1, x2, bend = start.x + BOX_WIDTH * 0.7, end.x + BOX_WIDTH * 0.7, GAP_Y / 2
    y1, y2 = start.y + BOX_HEIGHT, end.y
    if end.y > start.y:
        first, last = y1 + bend, y2 - bend
    elif end.y == start.y:
        y2 += BOX_HEIGHT
        first = last = y1 + bend
    else:
        y1, y2 = start.y, end.y + BOX_HEIGHT
        first, last = y1 - bend, y2 + bend
    curve = f"M{x1:g} {y1:g}C{x1:g} {first:g} {x2:g} {last:g} {x2:g} {y2:g}"
    return f'<path class="useful" d="{curve}"/>'


def drawing(tree: Tree, lang: str) -> str:
    """Return the tree as SVG. It is hidden from assistive technology: the list says the same."""
    places = layout(tree)
    if not places:
        return ""
    width = max(place.x for place in places.values()) + BOX_WIDTH + MARGIN
    height = max(place.y for place in places.values()) + BOX_HEIGHT + MARGIN
    by_id = {node["id"]: node for node in tree["nodes"]}
    lines: list[str] = []
    boxes: list[str] = []
    for node in tree["nodes"]:
        x, y = places[node["id"]]
        for name in node["requires"]:
            start = places[name]
            x1, y1, x2 = start.x + BOX_WIDTH / 2, start.y + BOX_HEIGHT, x + BOX_WIDTH / 2
            bend = GAP_Y / 2
            curve = f"M{x1:g} {y1:g}C{x1:g} {y1 + bend:g} {x2:g} {y - bend:g} {x2:g} {y:g}"
            lines.append(f'<path d="{curve}"{ends(by_id[name], node)}/>')
        optional = node["importance"] == OPTIONAL
        lines += [useful_line(places[m["block"]], Place(x, y)) for m in node["needed_by"]]
        title = textwrap.wrap(
            node["title"][lang], TITLE_WIDTH, max_lines=TITLE_LINES, placeholder="…"
        )
        top = y + BOX_HEIGHT / 2 + 5 - 9 * (len(title) - 1) - (8 if optional else 0)
        text = "".join(
            f'<tspan x="{x + 12:g}" y="{top + 18 * i:g}">{html.escape(line)}</tspan>'
            for i, line in enumerate(title)
        )
        if optional:
            note = words("tree", lang)["note"]
            text += f'</text><text class="note" x="{x + 12:g}" y="{y + BOX_HEIGHT - 8:g}">{note}'
        linked = "" if node["course"] == tree["course"] else " linked"
        linked += " optional" if optional else ""
        # A box of another course has square corners, an optional one a dashed edge.
        corner = 0 if node["course"] != tree["course"] else 8
        box = (
            f'<a href="{html.escape(box_url(node, lang))}" tabindex="-1" class="box{linked}"'
            f' data-block="{html.escape(node["progress"])}">'
            f'<rect x="{x:g}" y="{y:g}" width="{BOX_WIDTH}" height="{BOX_HEIGHT}" rx="{corner}"/>'
            f"<text>{text}</text>"
            f'<text class="mark" x="{x + BOX_WIDTH - 24:g}" y="{y + 20:g}"></text></a>'
        )
        boxes.append(box)
    return (
        f'<svg aria-hidden="true" width="{width:g}" height="{height:g}"'
        f' viewBox="0 0 {width:g} {height:g}"><g class="lines">{"".join(lines)}</g>'
        f"{''.join(boxes)}</svg>"
    )


def was_data(keys: list[str]) -> str:
    """Return the old names of a block as an attribute for the script."""
    return f' data-was="{html.escape(" ".join(keys))}"' if keys else ""


def optional_line(by_id: dict[str, TreeNode], node: TreeNode, lang: str) -> str:
    """Return the line that says when an optional block is useful, with links to those blocks."""
    say = words("tree", lang)
    reasons = " ".join(
        sentence_html(moment["when"].get(lang, "")) + f" ({node_link(other, lang)})"
        for moment in node["needed_by"]
        for other in [by_id[moment["block"]]]
    )
    when = f" {say['when']}: {reasons}" if reasons else ""
    return f'<p><span class="ui-badge">{say["optional"]}</span>{when}</p>'


def list_item(tree: Tree, node: TreeNode, lang: str, about: About) -> str:
    """Return one block of the list: its link, what it needs and gives, and its state."""
    say = words("tree", lang)
    by_id = {item["id"]: item for item in tree["nodes"]}
    title = html.escape(node["title"][lang])
    needs = [by_id[name] for name in node["requires"]]
    parts = [
        node_link(node, lang, "title"),
        '<span class="state" hidden></span>',
        updated_badge(lang),
        '<span class="ui-badge relation" hidden></span>',
    ]
    details: list[str] = []
    if about.time:
        details.append(f'<span class="time">{html.escape(about.time)}</span>')
    if node["course"] != tree["course"]:
        details.append(f"{say['course']}: {html.escape(node['course'])}")
    if needs:
        links = ", ".join(node_link(n, lang) for n in needs)
        details.append(f"{say['needs']}: {links}")
    gives = ", ".join(tree["skills"][skill][lang] for skill in node["provides"])
    details.append(f"{say['gives']}: {html.escape(gives)}")
    if node["importance"] == OPTIONAL:
        parts.append(optional_line(by_id, node, lang))
    parts.append(f"<p>{'. '.join(details)}.</p>")
    label = (
        f'<label hidden><input type="checkbox"> {say["mark"]}'
        f'<span class="only-read">: {title}</span></label>'
    )
    parts.append(label)
    if about.goal:
        # The panel shows it; the page of the block starts with it.
        parts.append(f'<p class="goal" hidden>{html.escape(about.goal)}</p>')
    name = f'<span class="only-read">: {title}</span>'
    parts.append(f'<button type="button" class="ui-chip way" hidden>{say["way"]}{name}</button>')
    required = html.escape(" ".join(n["progress"] for n in needs))
    was = was_data(node["was"])
    was += " data-optional" if node["importance"] == OPTIONAL else ""
    return (
        f'<li class="ui-card" id="block-{html.escape(node["id"])}"'
        f' data-block="{html.escape(node["progress"])}" data-needs="{required}"{was}>'
        f"{''.join(parts)}</li>"
    )


def key_lines(tree: Tree, lang: str) -> str:
    """Return what stands beside the drawing: where to start, and what the marks mean.

    Without the script the start is the first core block; the script moves it to the first one to
    do, and shows the legend together with the marks.
    """
    say = words("tree", lang)
    with_page = [node for node in tree["nodes"] if node["url"].get(lang)]
    core = [node for node in with_page if node["importance"] != OPTIONAL] or with_page
    start = "".join(
        f'<p id="start">{say["start"]}: {node_link(node, lang)}</p>\n' for node in core[:1]
    )
    marks = "".join(
        f'<li><span class="sign-{state}" aria-hidden="true"></span> {say[state]}</li>'
        for state in ("done", "available", "locked")
    )
    return f'{start}<ul class="legend" hidden>{marks}</ul>\n'


def panel(lang: str) -> str:
    """Return the panel of the chosen block, empty: the script fills, moves and shows it."""
    say = words("tree", lang)
    data = " ".join(
        f'data-{key.replace("_", "-")}="{html.escape(say[key])}"'
        for key in ("on_way", "way_done", "way_after")
    )
    return (
        f'<section id="panel" class="ui-card" tabindex="-1" aria-labelledby="panel-title" {data}'
        ' hidden>\n<h2 id="panel-title"></h2>\n<p class="panel-facts"></p>\n'
        f'<p class="panel-goal"></p>\n<h3>{say["way_title"]}</h3>\n'
        f'<p class="way-none">{say["way_none"]}</p>\n<ol class="way-list"></ol>\n'
        f'<p class="panel-after">{say["opens"]}: <span></span></p>\n'
        f'<p class="panel-go"><a class="button">{say["open"]}</a>'
        f' <button type="button" class="ui-chip close">{say["close"]}</button></p>\n</section>\n'
    )


def tree_body(tree: Tree, lang: str, picture: str, about: dict[str, About] | None = None) -> str:
    """Return the body of the tree page in one language, with the drawing above the list.

    `about` holds the goal and the time of a block by its name in the learner's log.
    """
    about = about or {}
    say = words("tree", lang)
    sections: list[str] = []
    for step in sorted({node["step"] for node in tree["nodes"]}):
        items = "".join(
            list_item(tree, n, lang, about.get(n["progress"], About("", "")))
            for n in tree["nodes"]
            if n["step"] == step
        )
        heading = say["step"].format(number=step)
        sections.append(f'<h2>{heading}</h2>\n<ul class="blocks">{items}</ul>')
    if any(node["importance"] == OPTIONAL for node in tree["nodes"]):
        say = {**say, "count": say["count_optional"]}
    data = " ".join(
        f'data-{key}="{html.escape(say[key])}"'
        for key in ("done", "available", "locked", "count", "sure")
    )
    head = (
        f"<h1>{say['tree']}</h1>\n"
        f"<p>{say['intro']} <span data-private>{say['private']}</span></p>\n"
        f"<noscript><p>{say['no_script']}</p></noscript>\n"
        f"{key_lines(tree, lang)}"
        f'<p class="hint" hidden>{say["choose"]}</p>\n<div class="map">\n'
        f'<div class="drawing" role="region" tabindex="0" aria-label="{say["drawing"]}">'
        f"{picture}</div>\n{panel(lang)}</div>\n"
        f'<div id="tree" {data}>\n<p id="count" role="status"></p>\n'
    )
    reset = (
        f'<p><button type="button" id="reset" class="ui-chip" hidden>{say["reset"]}</button></p>'
    )
    return "\n".join([head, *sections, reset, "</div>"])
