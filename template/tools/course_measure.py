"""`course.py materials`: open the links of the materials, count them and report what went wrong.

A page is data from a stranger: it is read with the limits of course_fetch.py, parsed and never
run, and only numbers of it are kept. Its text is neither stored nor printed.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from html.parser import HTMLParser
from typing import TYPE_CHECKING, NamedTuple, cast, override

from course_fetch import FetchError, Page, fetch_page
from course_map import all_refs, closure, find_block, load_all
from course_materials import (
    NUMBERS_NAME,
    Material,
    Numbers,
    materials_of,
    numbers_text,
    read_numbers,
)
from course_time import count_markdown, count_words

if TYPE_CHECKING:
    from pathlib import Path

    from course_map import Block

# What a page shows around its text.
SKIPPED = {"script", "style", "noscript", "template", "svg", "nav", "header", "footer", "aside"}
BODIES = {"main", "article"}
# `PT1H2M3S`, also with days; a number of more than six digits is not a length.
DURATION = re.compile(
    r"P(?:(\d{1,6})D)?T(?:(\d{1,6})H)?(?:(\d{1,6})M)?(?:(\d{1,6})(?:\.\d{1,9})?S)?\Z"
)
JSON_DURATION = re.compile(r'"duration"\s*:\s*"(P[^"]{1,30})"')
# A count moved by this share (and by more than a few) means the page changed.
CHANGED_SHARE = 0.1
CHANGED_LEAST = 5
MOST_SECONDS_OF_VIDEO = 100 * 3600


def seconds_of(text: str) -> int:
    """Return the seconds of `PT1H2M3S` or `723`; 0 for anything else."""
    if text.isascii() and text.isdigit():
        found = int(text[:9])
    else:
        match = DURATION.match(text)
        if match is None:
            return 0
        days, hours, minutes, seconds = (int(part or 0) for part in match.groups())
        found = ((days * 24 + hours) * 60 + minutes) * 60 + seconds
    return found if found <= MOST_SECONDS_OF_VIDEO else 0


class Reader(HTMLParser):
    """Collect the text, the code and the video length of a page."""

    def __init__(self) -> None:
        """Start empty."""
        super().__init__(convert_charrefs=True)
        self.skipped: list[str] = []
        self.bodies: int = 0
        self.pre: int = 0
        # (all of the page, only of <main> and <article>)
        self.text: tuple[list[str], list[str]] = ([], [])
        self.code: tuple[list[str], list[str]] = ([], [])
        self.data: list[str] = []
        self.in_data: bool = False
        self.seconds: int = 0

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = {name: value or "" for name, value in attrs}
        if tag == "meta":
            name = given.get("itemprop") or given.get("property") or given.get("name")
            if name in {"duration", "video:duration", "og:video:duration"}:
                self.seconds = self.seconds or seconds_of(given.get("content", ""))
            return
        if tag in SKIPPED:
            self.skipped.append(tag)
            self.in_data = tag == "script" and given.get("type") == "application/ld+json"
        self.bodies += tag in BODIES
        self.pre += tag == "pre"

    @override
    def handle_endtag(self, tag: str) -> None:
        if tag in self.skipped:
            del self.skipped[len(self.skipped) - 1 - self.skipped[::-1].index(tag)]
            self.in_data = False
        if tag in BODIES and self.bodies:
            self.bodies -= 1
        if tag == "pre" and self.pre:
            self.pre -= 1

    @override
    def handle_data(self, data: str) -> None:
        if self.in_data:
            self.data.append(data)
        if self.skipped:
            return
        kept = self.code if self.pre else self.text
        kept[0].append(data)
        if self.bodies:
            kept[1].append(data)

    def numbers(self) -> Numbers:
        """Return the numbers of the page: of its main part when it names one."""
        part = 1 if count_words(" ".join(self.text[1])) else 0
        lines = "".join(self.code[part]).split("\n")
        video = self.seconds
        if not video:
            found = JSON_DURATION.search("".join(self.data))
            video = seconds_of(found.group(1)) if found else 0
        words = count_words(" ".join(self.text[part]))
        return Numbers(words, sum(bool(line.strip()) for line in lines), video)


def page_numbers(page: Page) -> Numbers | None:
    """Return the numbers of an answer; None for one that cannot be counted."""
    if page.cut:
        return None
    try:
        text = page.body.decode(page.charset, errors="replace")
    except (LookupError, ValueError):
        text = page.body.decode("utf-8", errors="replace")
    if page.content_type in {"text/plain", "text/markdown"}:
        counted = count_markdown(text)
        return Numbers(counted.words, counted.code, 0)
    if page.content_type not in {"text/html", "application/xhtml+xml"}:
        return None
    reader = Reader()
    try:
        reader.feed(text)
        reader.close()
    except (AssertionError, ValueError):
        # The parser of the standard library gives up on some broken markup.
        return None
    return reader.numbers()


def changed(before: Numbers, after: Numbers) -> list[str]:
    """Return what moved by more than a tenth."""
    return [
        f"{name} {old} -> {new}"
        for name, old, new in zip(Numbers._fields, before, after, strict=True)
        if abs(new - old) > max(CHANGED_LEAST, old * CHANGED_SHARE)
    ]


class Report(NamedTuple):
    """What a run found."""

    problems: list[str]
    notes: list[str]
    links: int
    filled: int


def course_materials_of(root: Path) -> dict[str, list[Material]]:
    """Return the materials of every block that the course shows, by address."""
    courses = load_all(root)
    course = courses[""]
    blocks: list[Block] = [*course["blocks"]]
    blocks += [
        cast("Block", find_block(courses, node))
        for node in closure(courses, all_refs(course))
        if node[0]
    ]
    found: dict[str, list[Material]] = {}
    for block in blocks:
        for material in materials_of(block, course["languages"]):
            found.setdefault(material.url, []).append(material)
    return found


def lacks(material: Material, numbers: Numbers | None) -> str:
    """Return why a material still has no time, or ""."""
    if material.minutes is not None or material.kind == "lookup":
        return ""
    if material.kind == "do":
        return "a `do` material needs minutes"
    if material.kind == "watch" and not (numbers and numbers.seconds):
        return "the page names no video length: write minutes"
    if material.kind == "read" and not (numbers and (numbers.words or numbers.code)):
        return "there is nothing to count: write minutes"
    return ""


def measure(root: Path, *, update: bool = False) -> Report:
    """Open every link, write the numbers of the new ones and report the dead and changed ones.

    The numbers of a page that changed stay until `update`: a person looks at it first.
    """
    known, broken = read_numbers(root)
    kept: dict[str, Numbers] = {}
    problems, notes, filled = list(broken), list[str](), 0
    materials = course_materials_of(root)
    for url, uses in sorted(materials.items()):
        before = known.get(url)
        if before is not None:
            kept[url] = before
        try:
            page = fetch_page(url)
        except FetchError as error:
            problems.append(f"dead: {url}: {error}")
            continue
        # A sign-in page or a parked domain answers 200 on another host.
        there = urllib.parse.urlsplit(page.url).hostname
        if there != urllib.parse.urlsplit(url).hostname:
            problems.append(f"moved: {url}: leads to {json.dumps(page.url)}")
            continue
        numbers = page_numbers(page)
        if numbers is not None:
            moved = changed(before, numbers) if before is not None else []
            if moved and not update:
                problems.append(f"changed: {url}: {', '.join(moved)}")
            elif before is None or update:
                filled += before != numbers
                kept[url] = numbers
        notes += sorted({f"{url}: {why}" for use in uses if (why := lacks(use, kept.get(url)))})
    file = root / NUMBERS_NAME
    if kept:
        _ = file.write_text(numbers_text(kept), encoding="utf-8")
    else:
        file.unlink(missing_ok=True)
    return Report(problems, notes, len(materials), filled)
