"""The parts of a Markdown text of a block, and the fences around code."""

from __future__ import annotations

import html
import re
from typing import NamedTuple

# The quiz of a block (course_quiz.py).
QUIZ_FILE = "quiz.yaml"
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def sentence_html(text: str) -> str:
    """Return a sentence of course.yaml as HTML, with the words in backticks as code."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(text))


class Item(NamedTuple):
    """One `## ` part of a study file: a question or a task, and its `### ` parts in order."""

    title: str
    body: str
    parts: list[tuple[str, str]]


def headings(text: str) -> list[tuple[int, str, list[str]]]:
    """Split a text into (heading level, title, lines); a `#` inside a code fence is no heading."""
    found: list[tuple[int, str, list[str]]] = [(0, "", [])]
    fence = ""
    for line in text.split("\n"):
        mark = FENCE.match(line)
        if mark and not fence:
            fence = mark[1]
        elif mark and mark[1].startswith(fence) and not line.strip(" `~"):
            fence = ""
        level = len(line) - len(line.lstrip("#"))
        if not mark and not fence and 1 <= level <= len("###") and line[level : level + 1] == " ":
            found.append((level, line[level:].strip(), []))
        else:
            found[-1][2].append(line)
    return found


def study_items(text: str) -> list[Item]:
    """Read a self-check or a hints file."""
    items: list[Item] = []
    for level, title, lines in headings(text):
        body = "\n".join(lines).strip()
        if level == len("##"):
            items.append(Item(title, body, []))
        elif level == len("###") and items:
            items[-1].parts.append((title, body))
    return items


def fenced(code: str, language: str = "") -> str:
    """Return code between fences that it cannot close."""
    longest = max((run.end() - run.start() for run in re.finditer(r"`{3,}", code)), default=2)
    fence = "`" * (longest + 1)
    body = code.rstrip("\n")
    return f"{fence}{language}\n{body}\n{fence}"
