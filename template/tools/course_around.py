"""What stands around a block: the map on its page, what it opens, "What is new", the script data.

Everything comes from the nodes of the technology tree, so a page and the tree say the same.
"""

from __future__ import annotations

import html
import json
from typing import TYPE_CHECKING

from course_changes import change_text, history_section, kind_badge, updated_box
from course_map import words
from course_optional import OPTIONAL
from course_tree import was_data

if TYPE_CHECKING:
    from course_map import Change
    from course_tree import TreeNode

# The map names so many of the blocks that a block opens; the list at the end names all.
MOST = 3


def blocks_script(nodes: list[TreeNode], lang: str) -> str:
    """Return the blocks for the scripts: a page opened from disk may not read tree.json."""
    names = {node["id"]: node["progress"] for node in nodes}
    entries = [
        {
            "names": [node["progress"], *node["was"]],
            "title": node["title"][lang],
            "url": node["url"][lang],
            "needs": [names[other] for other in node["requires"]],
            "version": node["version"],
            "changes": [
                {"version": change["version"], "date": change["date"]} for change in node["changes"]
            ],
        }
        for node in nodes
    ]
    return f"window.courseBlocks = {json.dumps(entries, ensure_ascii=False)};\n"


def node_of(nodes: list[TreeNode], progress: str) -> TreeNode | None:
    """Return the node of a block by its name in the learner's log.

    Of two pinned versions of a block the tree shows one, which may know the other's name as old.
    """
    exact = (node for node in nodes if node["progress"] == progress)
    return next(exact, None) or next((node for node in nodes if progress in node["was"]), None)


def opened(nodes: list[TreeNode], node: TreeNode) -> list[TreeNode]:
    """Return the blocks that require this one directly: the core ones first."""
    found = [other for other in nodes if node["id"] in other["requires"]]
    return sorted(found, key=lambda other: other["importance"] == OPTIONAL)


def link(node: TreeNode, lang: str, up: str) -> str:
    """Return a link to a block from a page that stands `up` from the root of the site."""
    url = node["url"][lang]
    address = url if url.startswith("https:") else up + url
    return f'<a href="{html.escape(address)}">{html.escape(node["title"][lang])}</a>'


def item(node: TreeNode, lang: str, up: str, more: str = "") -> str:
    """Return a block in a list; the script fills its state."""
    note = ""
    if node["importance"] == OPTIONAL:
        note = f" <small>({html.escape(words('tree', lang)['note'])})</small>"
    return (
        f'<li data-block="{html.escape(node["progress"])}"{was_data(node["was"])}>'
        f'{link(node, lang, up)}{note}<span class="state" hidden></span>{more}</li>'
    )


def around_map(nodes: list[TreeNode], node: TreeNode, lang: str, up: str) -> str:
    """Return the small map at the top of a block page: what it needs, itself, what it opens."""
    say, tree = words("around", lang), words("tree", lang)
    by_id = {other["id"]: other for other in nodes}
    needs = [item(by_id[name], lang, up) for name in node["requires"]]
    after = opened(nodes, node)
    # One more than fits is named too: "1 more" takes the same place.
    shown = after if len(after) <= MOST + 1 else after[:MOST]
    opens = [item(other, lang, up) for other in shown]
    if len(shown) < len(after):
        text = say["more"].format(count=len(after) - len(shown))
        opens.append(f'<li><a href="#opens">{text}</a></li>')
    data = " ".join(f'data-{key}="{html.escape(tree[key])}"' for key in ("done", "available"))

    def column(name: str, items: list[str], none: str) -> str:
        found = f"<ul>{''.join(items)}</ul>" if items else f"<p>{none}</p>"
        return f'<div class="{name}"><p class="label">{say[name]}</p>\n{found}</div>\n'

    return (
        f'<nav class="around" aria-label="{html.escape(say["around"])}" {data}'
        f' data-locked="{html.escape(say["later"])}">\n'
        f"{column('needs', needs, say['nothing'])}"
        f'<div class="here"><p class="label">{say["here"]}</p>\n'
        f"<p><strong>{html.escape(node['title'][lang])}</strong></p>\n"
        f'<p><a href="{up}tree.{lang}.html#block-{html.escape(node["id"])}">{say["tree"]}</a></p>'
        f"</div>\n{column('opens', opens, say['end'])}</nav>\n"
    )


def opens_section(nodes: list[TreeNode], node: TreeNode, lang: str, up: str) -> str:
    """Return the blocks that this one opens, each with what else it needs; empty without any.

    The heading becomes "You can now start" when the script knows that this block is done.
    """
    say = words("around", lang)
    by_id = {other["id"]: other for other in nodes}
    items: list[str] = []
    for other in opened(nodes, node):
        rest = [link(by_id[name], lang, up) for name in other["requires"] if name != node["id"]]
        more = f' <small class="also">{say["also"]}: {", ".join(rest)}</small>' if rest else ""
        items.append(item(other, lang, up, more))
    if not items:
        return ""
    tree = words("tree", lang)
    data = " ".join(
        f'data-{key}="{html.escape(text)}"'
        for key, text in (
            ("now", say["now"]),
            ("still", say["still"]),
            ("done", tree["done"]),
            ("available", tree["available"]),
        )
    )
    return (
        f'<section id="opens" {data}>\n<h2>{say["opened"]}</h2>\n'
        f"<ul>{''.join(items)}</ul>\n</section>\n"
    )


def news(nodes: list[TreeNode]) -> list[tuple[Change, TreeNode]]:
    """Return every change of the course with its block, the newest day first."""
    found = [(change, node) for node in nodes for change in node["changes"]]
    return sorted(found, key=lambda pair: pair[0]["date"], reverse=True)


def news_body(nodes: list[TreeNode], lang: str) -> str:
    """Return the body of the page "What is new": every change, by day."""
    say = words("news", lang)
    days: dict[str, list[str]] = {}
    for change, node in news(nodes):
        version = say["version"].format(number=change["version"])
        item = (
            f'<li class="ui-card" data-block="{html.escape(node["progress"])}"'
            f' data-version="{change["version"]}">'
            f'<h3><a href="{html.escape(node["url"][lang])}">{html.escape(node["title"][lang])}</a>'
            f"</h3>\n<p>{change_text(change, lang)}</p>\n"
            f'<p class="ui-card__meta">{version} {kind_badge(change["kind"], lang)}'
            f' <span class="ui-badge updated" hidden>{say["updated"]}</span></p></li>'
        )
        days.setdefault(change["date"], []).append(item)
    parts = [
        f'<h2><time datetime="{day}">{day}</time></h2>\n<ul class="news">{"".join(items)}</ul>'
        for day, items in days.items()
    ]
    return "\n".join([f"<h1>{say['news']}</h1>\n<p>{say['intro']}</p>", *parts])


def around_parts(
    nodes: list[TreeNode], node: TreeNode | None, lang: str, up: str
) -> tuple[str, str, str]:
    """Return what a block page gets at its top, after "done" and at its end."""
    if node is None:
        return "", "", ""
    end = (
        f"{history_section(node['changes'], lang)}"
        f'<script src="{up}course_around.js" defer></script>\n'
    )
    top = updated_box(node["changes"], lang) + around_map(nodes, node, lang, up)
    return top, opens_section(nodes, node, lang, up), end
