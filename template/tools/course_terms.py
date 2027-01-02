"""Words that the texts for learners avoid, and the better ones: warnings of `check`.

The list for every course is `course_terms.yaml`; a course adds words of its own, or allows one with
a reason, under `terms` in course.yaml. Only prose is read: no code blocks, inline code, link
addresses or file names.
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, cast

import yaml
from course_map import WORDS
from course_markdown import QUIZ_FILE
from course_steps import STEPS_FILE
from markdown_it import MarkdownIt

if TYPE_CHECKING:
    from collections.abc import Iterator

    from course_map import Course

TERMS = Path(__file__).with_name("course_terms.yaml")
COURSE_FILE = "course.yaml"
# Every language that has a word file may have its own phrases.
CODES = sorted(file.stem for file in WORDS.glob("*.yaml"))
ENTRY_KEYS = {"term", "why", *CODES, *(f"avoid_{code}" for code in CODES)}
# What stands where code, an address or a file name was: no phrase reaches across it.
CUT = "\x00"
APOSTROPHES = "['\u2019\u02bc]"
# An address, or the name of a file, written without backticks.
SUFFIXES = "env|html|js|json|lock|log|md|ps1|pub|py|rs|sh|sql|toml|txt|ya?ml"
ADDRESS = re.compile(r"[a-z]+://[^\s)]+|[\w.~/-]*\w\.(?:" + SUFFIXES + r")(?!\w)")


class Avoided(NamedTuple):
    """One phrase that a language avoids, and what to write instead."""

    lang: str
    phrase: str
    better: str
    pattern: re.Pattern[str]


class Text(NamedTuple):
    """A piece of prose in one language, and the line of the file where it starts."""

    lang: str
    line: int
    text: str


def pattern(phrase: str) -> re.Pattern[str]:
    """Match the phrase as whole words, in any case; a word ending in `*` also matches its forms."""
    words = [
        re.escape(word.removesuffix("*")).replace("'", APOSTROPHES)
        + (r"\w*" if word.endswith("*") else "")
        for word in phrase.split()
    ]
    start = r"(?<!\w)" if phrase[0].isalnum() else ""
    end = r"(?!\w)" if phrase[-1].isalnum() else ""
    return re.compile(start + r"\s+".join(words) + end, re.IGNORECASE)


def avoided(entries: object, where: str, problems: list[str]) -> list[Avoided]:
    """Read a list of entries (`term`, `avoid_<lang>`, the better word under `<lang>`)."""
    if not isinstance(entries, list):
        problems.append(f"{where}: not a list")
        return []
    found: list[Avoided] = []
    for entry in cast("list[object]", entries):
        values = cast("dict[str, object]", entry) if isinstance(entry, dict) else {}
        name = values.get("term")
        if not isinstance(name, str) or not values.keys() <= ENTRY_KEYS:
            problems.append(f"{where}: an entry is `term` and some of {sorted(ENTRY_KEYS)}")
            continue
        for key, phrases in values.items():
            if not key.startswith("avoid_"):
                continue
            lang = key.removeprefix("avoid_")
            better = values.get(lang)
            listed = cast("list[object]", phrases) if isinstance(phrases, list) else [None]
            words = [word for word in listed if isinstance(word, str) and word.strip(" *")]
            if len(words) != len(listed):
                problems.append(f"{where}: {name}: {key} is not a list of phrases")
            if not isinstance(better, str) or not better.strip():
                if words:
                    problems.append(f"{where}: {name}: {key} has no better word under `{lang}`")
                continue
            found += [Avoided(lang, word, better, pattern(word.strip())) for word in words]
    return found


@cache
def shared() -> tuple[Avoided, ...]:
    """Return the list that every course gets."""
    entries = cast("object", yaml.safe_load(TERMS.read_text(encoding="utf-8")))
    problems: list[str] = []
    found = avoided(entries, TERMS.name, problems)
    if problems:
        raise SystemExit("\n".join(problems))
    return tuple(found)


def course_list(course: Course) -> tuple[list[Avoided], list[str], list[str]]:
    """Return (the phrases this course avoids, errors, warnings)."""
    own = course.get("terms", {})
    where = f"{COURSE_FILE}: terms"
    if not isinstance(own, dict) or not cast("dict[str, object]", own).keys() <= {"add", "allow"}:
        return list(shared()), [f"{where}: it holds `add` and `allow`"], []
    keys = cast("dict[str, object]", own)
    errors: list[str] = []
    warnings: list[str] = []
    found = [*shared(), *avoided(keys.get("add", []), f"{where}.add", errors)]
    allows = keys.get("allow", [])
    for allow in cast("list[object]", allows) if isinstance(allows, list) else [None]:
        values = cast("dict[str, object]", allow) if isinstance(allow, dict) else {}
        word, reason = values.get("word"), values.get("reason")
        if not (isinstance(word, str) and isinstance(reason, str) and reason.strip()):
            errors.append(f"{where}.allow: each entry is a `word` and the `reason` it is allowed")
            continue
        kept = [item for item in found if item.phrase.casefold() != word.casefold()]
        if len(kept) == len(found):
            warnings.append(f"{where}.allow: {word!r} is not in the list")
        found = kept
    return found, errors, warnings


def prose(markdown: str) -> Iterator[tuple[int, str]]:
    """Yield (line from 0, text) of the prose of a Markdown text."""
    line = 0
    for token in MarkdownIt("commonmark").enable("table").parse(markdown):
        if token.map:
            line = token.map[0]
        if token.type != "inline":
            continue
        parts: list[str] = []
        # The text of `<https://...>` is its address.
        address = False
        for child in token.children or []:
            if child.type in {"link_open", "link_close"} and child.markup == "autolink":
                address = child.type == "link_open"
            elif child.type in {"softbreak", "hardbreak"}:
                parts.append("\n")
            elif child.type in {"text", "text_special", "image"} and not address:
                parts.append(child.content)
            elif child.type in {"code_inline", "html_inline"}:
                parts.append(CUT)
        yield line, ADDRESS.sub(CUT, "".join(parts))


def markdown_texts(markdown: str, lang: str, first: int = 1) -> Iterator[Text]:
    """Yield the prose of a Markdown text that starts at line `first` of its file."""
    for line, text in prose(markdown):
        yield Text(lang, first + line, text)


def yaml_texts(document: str, languages: list[str]) -> Iterator[Text]:
    """Yield every value that stands under the key of a language, at any depth."""
    seen: set[int] = set()
    todo: list[object] = [yaml.compose(document, Loader=yaml.SafeLoader)]
    while todo:
        node = todo.pop()
        # An alias may lead back to a node: each one is read once.
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, yaml.SequenceNode):
            todo += cast("list[object]", node.value)
        if not isinstance(node, yaml.MappingNode):
            continue
        for key, value in cast("list[tuple[yaml.Node, yaml.Node]]", node.value):
            name = str(cast("object", key.value)) if isinstance(key, yaml.ScalarNode) else ""
            # The course's own list names the words that it avoids.
            if name == "terms":
                continue
            if name in languages and isinstance(value, yaml.ScalarNode):
                # The text of a `|` or `>` value begins on the next line.
                first = value.start_mark.line + (2 if value.style in {"|", ">"} else 1)
                yield from markdown_texts(str(cast("object", value.value)), name, first)
            else:
                todo.append(value)


def file_texts(file: Path, languages: list[str]) -> Iterator[Text]:
    """Yield the prose for learners of one file of a course; nothing for other files."""
    if file.suffix == ".yaml" and file.name in {COURSE_FILE, QUIZ_FILE, STEPS_FILE}:
        # A file that is no YAML is refused elsewhere.
        try:
            yield from yaml_texts(file.read_text(encoding="utf-8"), languages)
        except yaml.YAMLError:
            return
    elif file.suffix == ".md":
        # `uk.md`, `hints.uk.md`, `self-check.uk.md`, `pack.uk.md`.
        lang = file.name.removesuffix(".md").rpartition(".")[2]
        if lang in languages:
            yield from markdown_texts(file.read_text(encoding="utf-8"), lang)


def term_problems(root: Path, course: Course) -> tuple[list[str], list[str]]:
    """Return (errors, warnings): errors of the course's own list, warnings for avoided words."""
    phrases, errors, warnings = course_list(course)
    files = [root / COURSE_FILE]
    for block in course["blocks"]:
        files += sorted((root / "blocks" / block["id"]).glob("*"))
    for file in files:
        if not file.is_file():
            continue
        found: list[tuple[int, str]] = []
        for text in file_texts(file, course["languages"]):
            for item in phrases:
                if item.lang != text.lang:
                    continue
                for match in item.pattern.finditer(text.text):
                    line = text.line + text.text.count("\n", 0, match.start())
                    said = " ".join(match[0].split())
                    found.append((line, f"avoid «{said}», write: {item.better}"))
        name = file.relative_to(root).as_posix()
        warnings += [f"{name}:{line}: {message}" for line, message in sorted(set(found))]
    return errors, warnings
