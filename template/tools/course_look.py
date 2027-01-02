"""The look of a page: icons, framed code, the kinds of its sections and notes, its contents.

Everything is made while the site is built and works without a script. A section or a note gets its
kind from its first words (`kinds` and `notes` of the word files); an unknown one stays plain.
"""

from __future__ import annotations

import html
import re
from functools import cache
from typing import NamedTuple

from course_map import words
from pygments import lexers
from pygments.token import STANDARD_TYPES
from pygments.util import ClassNotFound

# Paths of Material Design Icons (Apache 2.0), most of them as in the UI kit (src/icons.ts).
ICONS = {
    "break": "M12,2L1,21H23M12,6L19.53,19H4.47M11,10V14H13V10M11,16V18H13V16",
    "build": (
        "M22.7,19L13.6,9.9C14.5,7.6 14,4.9 12.1,3C10.1,1 7.1,0.6 4.7,1.7L9,6L6,9L1.6,4.7C0.4,7.1 "
        "0.9,10.1 2.9,12.1C4.8,14 7.5,14.5 9.8,13.6L18.9,22.7C19.3,23.1 19.9,23.1 20.3,22.7L22.6,"
        "20.4C23.1,20 23.1,19.3 22.7,19Z"
    ),
    "check": (
        "M12 2C6.5 2 2 6.5 2 12S6.5 22 12 22 22 17.5 22 12 17.5 2 12 2M12 20C7.59 20 4 16.41 4 12"
        "S7.59 4 12 4 20 7.59 20 12 16.41 20 12 20M16.59 7.58L10 14.17L7.41 11.59L6 13L10 17L18 9"
        "L16.59 7.58Z"
    ),
    "exercise": (
        "M14.06,9L15,9.94L5.92,19H5V18.08L14.06,9M17.66,3C17.41,3 17.15,3.1 16.96,3.29L15.13,5.12"
        "L18.88,8.87L20.71,7.04C21.1,6.65 21.1,6 20.71,5.63L18.37,3.29C18.17,3.09 17.92,3 17.66,3"
        "M14.06,6.19L3,17.25V21H6.75L17.81,9.94L14.06,6.19Z"
    ),
    "hint": (
        "M12,2A7,7 0 0,1 19,9C19,11.38 17.81,13.47 16,14.74V17A1,1 0 0,1 15,18H9A1,1 0 0,1 8,17V"
        "14.74C6.19,13.47 5,11.38 5,9A7,7 0 0,1 12,2M9,21V20H15V21A1,1 0 0,1 14,22H10A1,1 0 0,1 9,"
        "21M12,4A5,5 0 0,0 7,9C7,11.05 8.23,12.81 10,13.58V16H14V13.58C15.77,12.81 17,11.05 17,9A5"
        ",5 0 0,0 12,4Z"
    ),
    "info": (
        "M11,9H13V7H11M12,20C7.59,20 4,16.41 4,12C4,7.59 7.59,4 12,4C16.41,4 20,7.59 20,12C20,"
        "16.41 16.41,20 12,20M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,"
        "0 12,2M11,17H13V11H11V17Z"
    ),
    "menu": "M3,6H21V8H3V6M3,11H21V13H3V11M3,16H21V18H3V16Z",
    "need": (
        "M9,1H19A2,2 0 0,1 21,3V19L19,18.13V3H7A2,2 0 0,1 9,1M15,20V7H5V20L10,17.82L15,20M15,5C"
        "16.11,5 17,5.9 17,7V23L10,20L3,23V7A2,2 0 0,1 5,5H15Z"
    ),
    "new": "M12,2L14.6,9.4L22,12L14.6,14.6L12,22L9.4,14.6L2,12L9.4,9.4Z",
    "predict": (
        "M11,18H13V16H11V18M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0"
        " 12,2M12,20C7.59,20 4,16.41 4,12C4,7.59 7.59,4 12,4C16.41,4 20,7.59 20,12C20,16.41 16.41,"
        "20 12,20M12,6A4,4 0 0,0 8,10H10A2,2 0 0,1 12,8A2,2 0 0,1 14,10C14,12 11,11.75 11,15H13C13"
        ",12.75 16,12.5 16,10A4,4 0 0,0 12,6Z"
    ),
    "run": "M8,5.14V19.14L19,12.14L8,5.14Z",
    "search": (
        "M9.5,3A6.5,6.5 0 0,1 16,9.5C16,11.11 15.41,12.59 14.44,13.73L14.71,14H15.5L20.5,19L19,"
        "20.5L14,15.5V14.71L13.73,14.44C12.59,15.41 11.11,16 9.5,16A6.5,6.5 0 0,1 3,9.5A6.5,6.5 0 "
        "0,1 9.5,3M9.5,5C7,5 5,7 5,9.5C5,12 7,14 9.5,14C12,14 14,12 14,9.5C14,7 12,5 9.5,5Z"
    ),
    "theme": (
        "M12,2A10,10 0 0,1 22,12A10,10 0 0,1 12,22A10,10 0 0,1 2,12A10,10 0 0,1 12,2M12,4A8,8 0 0"
        ",0 4,12A8,8 0 0,0 12,20V4Z"
    ),
}
# The icon of a kind that has none under its own name.
SAME_ICON = {
    "warning": "break",
    "short": "info",
    "enough": "check",
    "deeper": "need",
    "error": "break",
}
# The token classes that the kit's code.css colours; any other token stays plain text.
COLOURED = {
    *("nt", "na", "nb", "nv"),
    *("s", "s1", "s2", "sa", "sb", "sc", "sd", "se", "sh", "si", "sr", "ss", "sx", "dl", "l"),
    *("m", "mb", "mf", "mh", "mi", "mo", "il", "kc"),
    *("k", "kd", "kn", "kp", "kr", "kt", "ow"),
    *("c", "c1", "ch", "cm", "cp", "cpf", "cs"),
}
# How a language of a code block is called; any other shows its own name.
LANGUAGE_NAMES = {
    "bash": "Bash",
    "dockerignore": ".dockerignore",
    "dockerfile": "Dockerfile",
    "gitignore": ".gitignore",
    "html": "HTML",
    "json": "JSON",
    "markdown": "Markdown",
    "powershell": "PowerShell",
    "python": "Python",
    "rust": "Rust",
    "sh": "Shell",
    "sql": "SQL",
    "toml": "TOML",
    "yaml": "YAML",
}
# What a learner runs; a `text` block after it is what it prints.
RUNNABLE = {"bash", "javascript", "js", "powershell", "python", "rust", "sh", "shell", "sql"}
CODE = re.compile(r'<pre tabindex="0"><code class="language-([^"]+)">(.*?)</code></pre>', re.DOTALL)
HEADING = re.compile(r"<h2>(.*?)</h2>")
# A heading, or the edge of something that can hold one: a quote, a list.
HOLDER = re.compile(r"<h2>.*?</h2>|<(/?)(?:blockquote|ul|ol|details|div|table)\b[^>]*>")
NOTE = re.compile(r"(<blockquote>\n)?<p><strong>([^<]+)</strong>")
NEED = re.compile(r"\s*<blockquote>\n<p>(<strong>([^<]+)</strong>.*?)</p>\n</blockquote>\n")
TAG = re.compile(r"<[^>]*>")
NUMBER = re.compile(r"^\d+[.)]\s*")
BOX = re.compile(
    r'<(?P<tag>blockquote|p)(?: class="note (?P<kind>\w+)")?>(?P<icon>\n?<svg.*?</svg>)?', re.DOTALL
)
# The kinds of parts that are not steps, also with a number of their own.
AFTER = {"check", "hint", "enough", "deeper"}
SUMMARY_LENGTH = 170


class Entry(NamedTuple):
    """A line of the list of contents."""

    anchor: str
    # HTML: the heading without its links.
    title: str
    # A numbered part of the lesson, something to do; not a check or what comes after.
    step: bool = False


def icon(name: str) -> str:
    """Return an icon that only repeats what the words beside it say."""
    path = ICONS[SAME_ICON.get(name, name)]
    return f'<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="{path}"/></svg>'


def plain(markup: str) -> str:
    """Return the text of some HTML."""
    return " ".join(html.unescape(TAG.sub("", markup)).split())


@cache
def beginnings(part: str, lang: str) -> list[tuple[str, re.Pattern[str]]]:
    """Return the first words of each kind of a word file (`Run it | How to run`) as patterns."""
    return [
        (kind, re.compile("|".join(rf"{re.escape(one.strip())}(?!\w)" for one in text.split("|"))))
        for kind, text in words(part, lang).items()
    ]


def kind_of(part: str, text: str, lang: str) -> str:
    """Return the kind that a heading or the start of a note names, or an empty string."""
    text = NUMBER.sub("", text)
    return next((kind for kind, start in beginnings(part, lang) if start.match(text)), "")


def highlighted(code: str, language: str) -> str:
    """Return code as HTML with the classes of the kit; its text does not change."""
    try:
        lexer = lexers.find_lexer_class_by_name(language)(stripnl=False, ensurenl=False)
    except ClassNotFound:
        return html.escape(code)

    pieces: list[tuple[str, str]] = []
    for token, text in lexer.get_tokens(code):
        found = STANDARD_TYPES.get(token, "")
        name = found if found in COLOURED else ""
        if pieces and pieces[-1][0] == name:
            pieces[-1] = (name, pieces[-1][1] + text)
        else:
            pieces.append((name, text))
    if "".join(text for _, text in pieces) != code:
        # A lexer that normalises its input (a carriage return): the exact code matters more.
        return html.escape(code)
    return "".join(
        f'<span class="{name}">{html.escape(text)}</span>' if name else html.escape(text)
        for name, text in pieces
    )


def framed_code(body: str, lang: str, prefix: str = "code") -> str:
    """Frame each code block that names its language: a label, a copy button and colours.

    `text` is what a program prints when it is the next block after something to run, under the same
    heading, as for `course.py samples`; else it is a drawing or a file. `output` and `console` are
    always output. None of them gets a button.
    """
    say = words("site", lang)
    count, before, end = 0, "", 0

    def frame(match: re.Match[str]) -> str:
        nonlocal count, before, end
        count += 1
        language, code = match[1], html.unescape(match[2])
        name, button = f"{prefix}-{count}", ""
        label = LANGUAGE_NAMES.get(language, language)
        ran = before in RUNNABLE and not re.search(r"<h[1-6]\b", body[end : match.start()])
        before, end = language, match.end()
        if language in {"text", "console", "output"}:
            label = say["output"] if ran or language != "text" else say["plain_text"]
        else:
            spoken = html.escape(f"{say['copy_code']}: {label}")
            button = (
                f'<ui-copy data-target="#{name}"><span role="status">'
                f'<span data-when="copied">{say["copied"]}</span>'
                f'<span data-when="failed">{say["not_copied"]}</span></span>'
                f'<button type="button" aria-label="{spoken}">{say["copy_code"]}</button></ui-copy>'
            )
        return (
            f'<div class="code"><div class="code-bar"><span>{html.escape(label)}</span>{button}'
            f'</div><pre tabindex="0"><code id="{name}" class="language-{language}">'
            f"{highlighted(code, language)}</code></pre></div>"
        )

    return CODE.sub(frame, body)


def marked_notes(body: str, lang: str) -> str:
    """Give each paragraph or quote that starts with a known bold word the look of its kind."""

    def mark(match: re.Match[str]) -> str:
        quote, start = match[1], html.unescape(match[2])
        kind = kind_of("notes", start, lang)
        if not kind:
            return match[0]
        if quote:
            return f'<blockquote class="note {kind}">\n{icon(kind)}<p><strong>{match[2]}</strong>'
        return f'<p class="note {kind}">{icon(kind)}<strong>{match[2]}</strong>'

    return NOTE.sub(mark, body)


def without_need(body: str, lang: str) -> tuple[str, str]:
    """Take the "you need first" box from the start of a text; return its line and the rest."""
    found = NEED.match(body)
    if not found or kind_of("notes", html.unescape(found[2]), lang) != "need":
        return "", body
    line = re.sub(r"</?strong>", "", found[1])
    return line, body[found.end() :]


def few_boxes(body: str, most: int) -> str:
    """Leave at most so many boxes before the first heading; a warning always stays one."""
    first = next((heading.start() for heading in own_headings(body)), len(body))
    head, rest = body[:first], body[first:]
    boxes = [box for box in BOX.finditer(head) if box["tag"] == "blockquote" or box["kind"]]
    left = most - sum(box["kind"] == "warning" for box in boxes)

    def shown(box: re.Match[str]) -> str:
        nonlocal left
        if (box["tag"] == "p" and not box["kind"]) or box["kind"] == "warning":
            return box[0]
        left -= 1
        if left >= 0:
            return box[0]
        return '<blockquote class="aside">' if box["tag"] == "blockquote" else "<p>"

    return BOX.sub(shown, head) + rest


def slug(text: str, taken: set[str]) -> str:
    """Return a new anchor for a heading; the prefix keeps it apart from the ids of the page."""
    base = "s-" + ("-".join(re.findall(r"\w+", text.lower())) or "part")
    found, number = base, 1
    while found in taken:
        number += 1
        found = f"{base}-{number}"
    taken.add(found)
    return found


def own_headings(body: str) -> list[re.Match[str]]:
    """Return the `<h2>` of a text that stand in no quote, list or other element."""
    found: list[re.Match[str]] = []
    depth = 0
    for match in HOLDER.finditer(body):
        heading = HEADING.fullmatch(body, match.start(), match.end())
        if heading is None:
            depth += -1 if match[1] else 1
        elif depth == 0:
            found.append(heading)
    return found


def sections(body: str, lang: str, taken: set[str]) -> tuple[str, list[Entry]]:
    """Wrap each `<h2>` and what follows it into a section with an anchor and its kind."""
    found = own_headings(body)
    if not found:
        return body, []
    parts, entries = [body[: found[0].start()]], list[Entry]()
    for at, heading in enumerate(found):
        end = found[at + 1].start() if at + 1 < len(found) else len(body)
        text = plain(heading[1])
        kind = kind_of("kinds", text, lang)
        step = bool(NUMBER.match(text)) and kind not in AFTER
        title = re.sub(r"</?a\b[^>]*>", "", heading[1])
        entry = Entry(slug(text, taken), title if step else NUMBER.sub("", title), step)
        entries.append(entry)
        look, sign = (f" kind {kind}", icon(kind)) if kind else ("", "")
        parts += [
            f'<section class="part{look}" id="{html.escape(entry.anchor)}">{sign}\n',
            f"{body[heading.start() : end].rstrip()}\n</section>\n",
        ]
    return "".join(parts), entries


def contents(entries: list[Entry], lang: str) -> str:
    """Return the list of contents: closed at first, a script opens it on a wide screen."""
    if len(entries) < 2:  # noqa: PLR2004 (a list of one line leads nowhere)
        return ""
    items = [
        f'<li><a href="#{html.escape(entry.anchor)}">{entry.title}</a></li>' for entry in entries
    ]
    # What follows the last step stands apart: the quiz, the self-check, the hints.
    steps = max((at for at, entry in enumerate(entries, 1) if entry.step), default=0)
    lists = f"<ol>{''.join(items[:steps])}</ol>" if steps else ""
    if items[steps:]:
        lists += f'<ol class="rest">{"".join(items[steps:])}</ol>'
    title = words("site", lang)["contents"]
    # The box around it spans the lesson, so on a wide screen the list starts at its top.
    return (
        f'<div class="beside"><details class="contents"><summary>{title}</summary>\n'
        f'<nav aria-label="{html.escape(title)}">{lists}</nav></details></div>\n'
    )


def summary(body: str, lang: str) -> str:
    """Return a few words about a block from its rendered text: what is new, else its start."""
    start = ""
    for paragraph in re.finditer(r"<p>(.*?)</p>", body, re.DOTALL):
        markup = paragraph[1]
        bold = re.match(r"<strong>([^<]+)</strong>", markup)
        kind = kind_of("notes", html.unescape(bold[1]), lang) if bold else ""
        if kind == "new" and bold:
            start = plain(markup[bold.end() :])
            break
        if not kind and not start:
            start = plain(markup)
    if len(start) > SUMMARY_LENGTH:
        start = start[:SUMMARY_LENGTH].rpartition(" ")[0].rstrip(" ,;:—-(") + "…"
    return start[:1].upper() + start[1:]
