"""The word list `course_terms.yaml`, and where a course writes a word that it says to avoid."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict, cast

import yaml

if TYPE_CHECKING:
    from collections.abc import Iterator

TERMS = Path(__file__).with_name("course_terms.yaml")
# Code, comments and link targets are not prose. Fences first: they may hold backticks.
NOT_PROSE = re.compile(
    r"""
    ^[ \t]*(?P<fence>`{3,}|~{3,}).*?(?:^[ \t]*(?P=fence)[`~]*[ \t]*$|\Z)  # a fenced block
    | <!--.*?-->
    | (?P<ticks>`+)(?:(?!\n[ \t]*\n).)+?(?P=ticks)  # inline code, within one paragraph
    | (?<=\])\([^)\s]*\)  # the target of a link
    | https?://[^\s)>]+
    """,
    re.DOTALL | re.MULTILINE | re.VERBOSE,
)


class Term(TypedDict):
    """One entry of the word list."""

    term: str
    uk: str
    en: str
    avoid: dict[str, list[str]]
    why: str


@dataclass(frozen=True)
class Avoided:
    """One avoided entry of a language, as a pattern, and what to write instead."""

    pattern: re.Pattern[str]
    better: str


def terms() -> list[Term]:
    """Read the word list."""
    return cast("list[Term]", yaml.safe_load(TERMS.read_text("utf-8")))


def pattern(entry: str) -> re.Pattern[str]:
    """Return the pattern of an `avoid` entry: whole words, any case, `*` for any ending."""
    words = (re.escape(word).replace(r"\*", r"\w*") for word in entry.split())
    return re.compile(rf"(?<!\w){r'\s+'.join(words)}(?!\w)", re.IGNORECASE)


def avoided(lang: str) -> list[Avoided]:
    """Return what the texts in a language should not say."""
    return [
        Avoided(pattern(entry), cast("dict[str, str]", cast("object", term))[lang])
        for term in terms()
        for entry in term["avoid"].get(lang, [])
    ]


def prose(text: str) -> str:
    """Return the text without code, comments and link targets, with the same line numbers."""
    quote, letter = "\N{RIGHT SINGLE QUOTATION MARK}", "\N{MODIFIER LETTER APOSTROPHE}"
    plain = text.replace(quote, "'").replace(letter, "'")
    return NOT_PROSE.sub(lambda found: " " + "\n" * found[0].count("\n"), plain)


def found_words(text: str, lang: str) -> list[tuple[int, str, str]]:
    """Return (line, the words written, what to write) for each avoided word of a text."""
    plain = prose(text)
    return sorted(
        (plain.count("\n", 0, found.start()) + 1, " ".join(found[0].split()), entry.better)
        for entry in avoided(lang)
        for found in entry.pattern.finditer(plain)
    )


def texts(data: object, languages: list[str]) -> Iterator[tuple[str, str]]:
    """Yield (language, text) for every value under a language key in YAML data."""
    if isinstance(data, list):
        for item in cast("list[object]", data):
            yield from texts(item, languages)
    elif isinstance(data, dict):
        for key, value in cast("dict[object, object]", data).items():
            if isinstance(key, str) and key in languages and isinstance(value, str):
                yield key, value
            else:
                yield from texts(value, languages)


def file_language(file: Path, languages: list[str]) -> str:
    """Return the language of `uk.md` or `hints.uk.md`, or an empty string."""
    lang = file.stem.rsplit(".", 1)[-1]
    return lang if file.suffix == ".md" and lang in languages else ""


def term_warnings(root: Path, languages: list[str]) -> list[str]:
    """Return the avoided words in the lessons, quizzes and course.yaml of a course."""
    warnings: list[str] = []
    for file in [root / "course.yaml", *sorted((root / "blocks").rglob("*"))]:
        name = file.relative_to(root).as_posix()
        if lang := file_language(file, languages):
            warnings += [
                f"{name}:{line}: avoid '{word}', write '{better}'"
                for line, word, better in found_words(file.read_text("utf-8"), lang)
            ]
        elif file.name in {"course.yaml", "quiz.yaml"} and file.is_file():
            try:
                data = cast("object", yaml.safe_load(file.read_text("utf-8")))
            except (yaml.YAMLError, ValueError):
                continue  # the checks of the quiz and of the manifest say what is wrong with it
            warnings += [
                f"{name}: avoid '{word}', write '{better}'"
                for lang, text in texts(data, languages)
                for _, word, better in found_words(text, lang)
            ]
    return warnings
