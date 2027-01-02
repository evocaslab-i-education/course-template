"""The texts of a task with code and small tables; `blocks` in `course_tasks.js` reads them alike.

A part between ``` lines is code, lines that start with `|` are a table (the first row names the
columns), an empty line ends a paragraph. Words in backticks are code, as everywhere.
"""

from __future__ import annotations

import html
import re

from course_markdown import sentence_html

PART = re.compile(
    r"^```[^\n]*\n(?P<code>.*?)^```[ \t]*$|(?P<table>(?:^\|[^\n]*(?:\n|$))+)",
    re.MULTILINE | re.DOTALL,
)
CELL = re.compile(r"(?<!\\)\|")
RULE = re.compile(r"[|:\- ]+\Z")


def table_html(text: str) -> str:
    r"""Return the rows of a table; `\\|` is a bar inside a cell."""
    rows = [
        [cell.strip().replace("\\|", "|") for cell in CELL.split(line.strip())[1:-1]]
        for line in text.splitlines()
        if not RULE.fullmatch(line.strip())
    ]
    built = [
        "".join(f"<{tag}>{sentence_html(cell)}</{tag}>" for cell in row)
        for tag, row in zip(["th"] + ["td"] * len(rows), rows, strict=False)
    ]
    return f"<table>{''.join(f'<tr>{row}</tr>' for row in built)}</table>"


def paragraphs_html(text: str) -> str:
    """Return the plain part of a text as paragraphs."""
    return "".join(
        f"<p>{sentence_html(part.strip())}</p>"
        for part in re.split(r"\n[ \t]*\n", text)
        if part.strip()
    )


def blocks_html(text: str) -> str:
    """Return a text of a task as paragraphs, code and tables."""
    found: list[str] = []
    end = 0
    for match in PART.finditer(text):
        found.append(paragraphs_html(text[end : match.start()]))
        code = match["code"]
        found.append(
            table_html(match["table"])
            if code is None
            else f"<pre><code>{html.escape(code)}</code></pre>"
        )
        end = match.end()
    return "".join([*found, paragraphs_html(text[end:])])
