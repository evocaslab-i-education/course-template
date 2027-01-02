"""The part "In the simplest words" beside a hard idea, and blocks with nothing to try.

docs/simple-words.md is for authors. In a lesson it is a quote that starts with the heading in
bold, so every Markdown viewer shows it. The page shows it closed, as `<details>`: no script is
needed.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, cast

from course_map import load
from course_pages import named
from markdown_it import MarkdownIt

if TYPE_CHECKING:
    from pathlib import Path

    from markdown_it.token import Token

# language -> (heading, the three parts in their order). The last one says where the picture stops.
PARTS = {
    "en": ("In the simplest words", ("Picture", "Example", "Where the picture stops")),
    "uk": ("Найпростішими словами", ("Образ", "Приклад", "Де образ перестає бути правдою")),
    "ru": ("Самыми простыми словами", ("Образ", "Пример", "Где образ перестаёт быть верным")),
}
HEADINGS = {f"**{heading}**": parts for heading, parts in PARTS.values()}
# What a learner can act on in a block's page: a quiz at the end does not count.
TRY_FILE = re.compile(r"task-[1-9][0-9]*\.yaml\Z|explainer\.yaml\Z")


def quotes(tokens: list[Token]) -> list[tuple[int, int, tuple[str, ...]]]:
    """Return (start, end, parts) of every quote that is a simple part."""
    found: list[tuple[int, int, tuple[str, ...]]] = []
    for start, token in enumerate(tokens):
        if token.type != "blockquote_open" or start + 2 >= len(tokens):
            continue
        parts = HEADINGS.get(tokens[start + 2].content.strip())
        if parts is None:
            continue
        end = next(
            index
            for index in range(start + 1, len(tokens))
            if tokens[index].type == "blockquote_close" and tokens[index].level == token.level
        )
        found.append((start, end, parts))
    return found


def simple_parts(parser: MarkdownIt, markdown: str) -> str:
    """Render a text with its simple parts closed."""
    tokens = parser.parse(markdown)
    for start, end, _ in quotes(tokens):
        tokens[start].tag = tokens[end].tag = "details"
        tokens[start].attrSet("class", "simple")
        tokens[start + 1].tag = tokens[start + 3].tag = "summary"
    return cast("str", parser.renderer.render(tokens, parser.options, {}))


def lessons(files: dict[str, bytes], languages: list[str]) -> dict[str, list[list[str]]]:
    """Return language -> the problems of each simple part of its lesson."""
    found: dict[str, list[list[str]]] = {}
    for lang in languages:
        if f"{lang}.md" not in files:
            continue
        tokens = MarkdownIt("commonmark").parse(files[f"{lang}.md"].decode("utf-8", "replace"))
        found[lang] = []
        for start, end, parts in quotes(tokens):
            texts = [token.content for token in tokens[start:end] if token.type == "inline"]
            found[lang].append(
                [
                    f'it lacks "**{part}:** ..."'
                    for part in parts
                    if not any(re.match(rf"\*\*{part}:\*\*\s*\S", text) for text in texts)
                ]
            )
    return found


def simple_problems(block_id: str, files: dict[str, bytes], languages: list[str]) -> list[str]:
    """Return the errors: a simple part without its picture, example or limit."""
    return [
        f"{block_id}/{lang}.md: simple part {number}: {problem}"
        for lang, parts in lessons(files, languages).items()
        for number, problems in enumerate(parts, 1)
        for problem in problems
    ]


def simple_warnings(block_id: str, files: dict[str, bytes], languages: list[str]) -> list[str]:
    """Return a warning when the languages do not have the same number of simple parts."""
    counts = {lang: len(parts) for lang, parts in lessons(files, languages).items()}
    if len(set(counts.values())) <= 1:
        return []
    said = ", ".join(f"{lang} {count}" for lang, count in counts.items())
    return [f"{block_id}: the simple parts differ between the languages: {said}"]


def nothing_to_try(root: Path) -> list[str]:
    """Warn once about written blocks whose page only has text to read."""
    idle = [
        block["id"]
        for block in load(root)["blocks"]
        if block["status"] in {"draft", "ready"}
        and not named(block)
        and not any(TRY_FILE.match(file.name) for file in (root / "blocks" / block["id"]).glob("*"))
    ]
    if not idle:
        return []
    names = ", ".join(idle)
    return [f"{len(idle)} blocks have nothing to try on the page (docs/simple-words.md): {names}"]
