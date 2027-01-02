"""Extra materials of a block and its three times: the check, the numbers and the page.

`materials` of a block in course.yaml lists at most five links with a reason and a time; `time`
holds the author's estimate for exercises and quizzes. Reading time comes from the words and code
lines of the text. `materials.lock.json` holds the numbers that `course.py materials` counted on
the linked pages: numbers only, never their text. docs/materials.md says it for authors.
"""

from __future__ import annotations

import html
import json
import re
from typing import TYPE_CHECKING, NamedTuple, cast

from course_changes import is_day, whole
from course_fetch import url_problem
from course_map import Block, all_words, words
from course_markdown import sentence_html
from course_time import Counted, count_markdown, reading_minutes, span

if TYPE_CHECKING:
    from pathlib import Path

NUMBERS_NAME = "materials.lock.json"
NUMBERS_VERSION = 1
MOST_MATERIALS = 5
# What a learner does with it; `lookup` (look something up) takes no planned time.
MATERIAL_KINDS = ("read", "watch", "do", "lookup")
NEEDS = ("needed", "optional")
KEYS = ("url", "title", "kind", "need", "lang", "why", "minutes", "checked")
TIME_KEYS = ("practise", "optional")
LANGUAGE = re.compile(r"[a-z]{2,3}\Z")


class Material(NamedTuple):
    """A material that has the right form."""

    url: str
    title: str
    kind: str
    need: str
    lang: str
    why: dict[str, str]
    # The author's own number; None: counted from the page, when there is one.
    minutes: int | None


class Numbers(NamedTuple):
    """What was counted on a linked page."""

    words: int
    code: int
    # The length of its video, 0 when the page names none.
    seconds: int


class Times(NamedTuple):
    """The three times of a block in minutes; 0 means there is nothing to show."""

    read: float
    practise: float
    optional: float


def mapping(value: object) -> dict[str, object]:
    """Return a mapping of an unchecked file; anything else is empty."""
    return cast("dict[str, object]", value) if isinstance(value, dict) else {}


def one_line(value: object) -> bool:
    """Say whether a value is a text of one line."""
    return isinstance(value, str) and bool(value.strip()) and "\n" not in value.strip()


def minutes_of_entry_problems(values: dict[str, object]) -> list[str]:
    """Return what is wrong in the author's own time of a material."""
    if "minutes" not in values:
        return []
    if values.get("kind") == "lookup":
        return ["a lookup material takes no minutes"]
    if whole(values["minutes"]):
        return []
    return [f"minutes is not a whole number above 0: {values['minutes']!r}"]


def entry_problems(entry: object, languages: list[str]) -> list[str]:
    """Return what is wrong in one material."""
    if not isinstance(entry, dict):
        return [f"not a mapping with {', '.join(KEYS)}: {entry!r}"]
    values = mapping(cast("object", entry))
    problems = [f"unknown key {key}" for key in values if key not in KEYS]
    url = values.get("url")
    wrong = url_problem(url) if isinstance(url, str) else "no address"
    if wrong:
        problems.append(f"url: {wrong}: {url!r}")
    if not one_line(values.get("title")):
        problems.append("title is not one line of text")
    kind = values.get("kind")
    if kind not in MATERIAL_KINDS:
        problems.append(f"unknown kind {kind!r} (known: {', '.join(MATERIAL_KINDS)})")
    if values.get("need") not in NEEDS:
        problems.append(f"need is not {' or '.join(NEEDS)}: {values.get('need')!r}")
    lang = values.get("lang")
    if not isinstance(lang, str) or not LANGUAGE.match(lang):
        problems.append(f"lang is not a language code such as en or uk: {lang!r}")
    why = mapping(values.get("why"))
    problems += [f"no why.{name}, one line" for name in languages if not one_line(why.get(name))]
    problems += minutes_of_entry_problems(values)
    if not is_day(values.get("checked")):
        problems.append(
            f"checked is not the day you checked it, as 2026-12-25: {values.get('checked')}"
        )
    return problems


def entries_of(block: Block) -> list[object]:
    """Return `materials` as it stands in the file; anything but a list is one wrong entry."""
    entries = cast("object", block.get("materials", []))
    return cast("list[object]", entries) if isinstance(entries, list) else [entries]


def time_of(block: Block) -> dict[str, object]:
    """Return `time` of a block when it is a mapping."""
    return mapping(block.get("time"))


def materials_problems(block: Block, name: str, languages: list[str]) -> list[str]:
    """Return what is wrong in `materials` and `time` of a block."""
    problems: list[str] = []
    entries = entries_of(block)
    if len(entries) > MOST_MATERIALS:
        problems.append(f"{name}: {len(entries)} materials, at most {MOST_MATERIALS}")
    seen: set[str] = set()
    for number, entry in enumerate(entries, 1):
        problems += [
            f"{name}: material {number}: {text}" for text in entry_problems(entry, languages)
        ]
        url = mapping(entry).get("url")
        if isinstance(url, str):
            if url in seen:
                problems.append(f"{name}: material {number}: the same url twice")
            seen.add(url)
    if "time" in block:
        time = cast("object", block.get("time"))
        if not isinstance(time, dict) or not time:
            problems.append(f"{name}: time is not a mapping with {', '.join(TIME_KEYS)}: {time!r}")
        for key, value in time_of(block).items():
            if key not in TIME_KEYS:
                problems.append(f"{name}: time: unknown key {key} (reading is counted)")
            elif not whole(value):
                problems.append(f"{name}: time.{key} is not a whole number above 0: {value!r}")
    return problems


def materials_of(block: Block, languages: list[str]) -> list[Material]:
    """Return the materials that have the right form, the first five.

    The check names the others in this course; in a linked course they are left out.
    """
    found: list[Material] = []
    for entry in entries_of(block)[:MOST_MATERIALS]:
        if entry_problems(entry, languages):
            continue
        values = mapping(entry)
        found.append(
            Material(
                cast("str", values["url"]),
                cast("str", values["title"]),
                cast("str", values["kind"]),
                cast("str", values["need"]),
                cast("str", values["lang"]),
                cast("dict[str, str]", values["why"]),
                cast("int | None", values.get("minutes")),
            )
        )
    return found


def read_numbers(root: Path) -> tuple[dict[str, Numbers], list[str]]:
    """Return (the counted numbers by address, problems) of materials.lock.json."""
    file = root / NUMBERS_NAME
    if not file.is_file():
        return {}, []
    wrong = [f"{NUMBERS_NAME}: not the file of `course.py materials`; run it again"]
    try:
        data = mapping(cast("object", json.loads(file.read_text(encoding="utf-8"))))
    except (ValueError, RecursionError):
        return {}, wrong
    if data.get("lock") != NUMBERS_VERSION or not isinstance(data.get("materials"), dict):
        return {}, wrong
    found: dict[str, Numbers] = {}
    problems: list[str] = []
    for url, entry in mapping(data["materials"]).items():
        values = [mapping(entry).get(key) for key in Numbers._fields]
        if all(type(value) is int and value >= 0 for value in values):
            found[url] = Numbers(*cast("list[int]", values))
        else:
            problems = wrong
    return found, problems


def numbers_text(numbers: dict[str, Numbers]) -> str:
    """Return materials.lock.json."""
    entries = {url: numbers[url]._asdict() for url in sorted(numbers)}
    data = {"lock": NUMBERS_VERSION, "materials": entries}
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def minutes_of(material: Material, numbers: dict[str, Numbers]) -> float | None:
    """Return the time of a material; None when nobody gave it and nothing was counted."""
    if material.minutes is not None:
        return material.minutes
    counted = numbers.get(material.url)
    if counted is None:
        return None
    if material.kind == "watch":
        return counted.seconds / 60 or None
    if material.kind == "read":
        return reading_minutes(Counted(counted.words, counted.code), material.lang) or None
    return None


def untimed(
    block: Block, name: str, numbers: dict[str, Numbers], languages: list[str]
) -> list[str]:
    """Return the materials of a block that should have a time and have none."""
    return [
        f"{name}: {material.url}: no time; "
        + ("write minutes" if material.kind == "do" else "run `just materials` or write minutes")
        for material in materials_of(block, languages)
        if material.kind != "lookup" and minutes_of(material, numbers) is None
    ]


def block_times(
    block: Block, text: str, lang: str, numbers: dict[str, Numbers], languages: list[str]
) -> Times | None:
    """Return the three times of a block in a language; None for a block that gives none of them.

    Reading is the block's text and the needed materials to read or watch. Practise is the author's
    estimate and the needed materials to do. Optional is apart from both.
    """
    materials = materials_of(block, languages)
    time = {key: value for key, value in time_of(block).items() if whole(value)}
    if not materials and not time:
        return None
    read = reading_minutes(count_markdown(text), lang)
    practise = float(cast("int", time.get("practise", 0)))
    optional = float(cast("int", time.get("optional", 0)))
    for material in materials:
        minutes = None if material.kind == "lookup" else minutes_of(material, numbers)
        if minutes is None:
            continue
        if material.need == "optional":
            optional += minutes
        elif material.kind == "do":
            practise += minutes
        else:
            read += minutes
    return Times(read, practise, optional)


def shown_time(minutes: float, lang: str) -> str:
    """Return a time as a range, such as "20 to 30 min"."""
    say = words("materials", lang)
    low, high = span(minutes)
    return say["range"].format(low=low, high=high) if low else say["up_to"].format(high=high)


def time_lines(times: Times, lang: str) -> list[str]:
    """Return the three times as lines of the facts of a block (HTML)."""
    say = words("materials", lang)
    return [
        f"<span>{html.escape(say[key].format(time=shown_time(minutes, lang)))}</span>"
        for key, minutes in zip(("time_read", "time_practise", "time_optional"), times, strict=True)
        if minutes > 0
    ]


def material_item(material: Material, lang: str, numbers: dict[str, Numbers]) -> str:
    """Return one material: the link, what it is, how long, and why."""
    say = words("materials", lang)
    facts = [say[material.kind]]
    if material.lang != lang:
        name = all_words(material.lang).get("language", {}).get("name", material.lang)
        facts.append(say["language"].format(name=name))
    minutes = None if material.kind == "lookup" else minutes_of(material, numbers)
    if minutes is not None:
        facts.append(shown_time(minutes, lang))
    return (
        f'<li><a href="{html.escape(material.url)}" rel="noreferrer">'
        f"{html.escape(material.title)}</a> ({html.escape(', '.join(facts))}): "
        f"{sentence_html(material.why.get(lang, ''))}</li>"
    )


def materials_section(
    block: Block, lang: str, numbers: dict[str, Numbers], languages: list[str]
) -> str:
    """Return the materials of a block, the needed ones apart from the optional ones, or ""."""
    materials = materials_of(block, languages)
    if not materials:
        return ""
    say = words("materials", lang)
    parts = [f"<h2>{say['materials']}</h2>\n"]
    for need in NEEDS:
        items = [material_item(m, lang, numbers) for m in materials if m.need == need]
        if items:
            parts.append(f"<h3>{say[need]}</h3>\n<ul>{''.join(items)}</ul>\n")
    return "".join(parts)
