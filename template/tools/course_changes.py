"""What the versions of the blocks changed: the check, the history of a block, the badges.

A block whose `version` is above 1 says in `changes` what each version brought. The learner's log
holds the version that was finished, so `course_updates.js` can say what is new since then.
"""

from __future__ import annotations

import html
from datetime import date
from typing import cast

from course_map import Block, Change, Course, words
from course_markdown import sentence_html

# What a learner who finished the block does about it: nothing; have a look; repeat that part.
CHANGE_KINDS = ("fix", "added", "changed")


def whole(value: object) -> bool:
    """Say whether a value is a whole number above 0."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def is_day(value: object) -> bool:
    """Say whether a value is a day such as `2026-12-25`."""
    if not isinstance(value, str):
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def entry_problems(entry: object, version: int, languages: list[str]) -> list[str]:
    """Return what is wrong in one entry of `changes` of a block at a version."""
    if not isinstance(entry, dict):
        return [f"not an entry with `version`, `date`, `kind` and `text`: {entry}"]
    values = cast("dict[str, object]", entry)
    number, kind, text = values.get("version"), values.get("kind"), values.get("text")
    problems: list[str] = []
    if not whole(number) or cast("int", number) > version:
        problems.append(f"the version is not 1 to {version}, the block's own: {number}")
    if not is_day(values.get("date")):
        problems.append(f"the date is not a day such as 2026-12-25: {values.get('date')}")
    # A tuple: a value from the file may be a list, which no set takes.
    if kind not in CHANGE_KINDS:
        problems.append(f"unknown kind {kind} (known: {', '.join(CHANGE_KINDS)})")
    texts = cast("dict[str, object]", text) if isinstance(text, dict) else {}
    lines = {lang: line for lang, line in texts.items() if isinstance(line, str)}
    problems += [
        f"no text.{lang}, one line"
        for lang in languages
        if not lines.get(lang, "").strip() or "\n" in lines[lang].strip()
    ]
    return problems


def entries_of(block: Block) -> list[object]:
    """Return `changes` as it stands in the file; anything but a list is one wrong entry."""
    entries = cast("object", block.get("changes", []))
    return cast("list[object]", entries) if isinstance(entries, list) else [entries]


def text_of(entry: Change) -> dict[str, str]:
    """Return the sentences of an entry; one of a linked course may have none."""
    text = cast("object", entry.get("text"))
    return dict(cast("dict[str, str]", text)) if isinstance(text, dict) else {}


def changes_of(block: Block) -> list[Change]:
    """Return the entries that have the right form, the newest first.

    The check names the others in this course; in a linked course they are left out.
    """
    version = cast("object", block.get("version", 1))
    limit = cast("int", version) if whole(version) else 1
    good = [
        cast("Change", entry) for entry in entries_of(block) if not entry_problems(entry, limit, [])
    ]
    found: list[Change] = [
        {
            "version": entry["version"],
            "date": entry["date"],
            "kind": entry["kind"],
            "text": text_of(entry),
        }
        for entry in good
    ]
    return sorted(found, key=lambda entry: (entry["version"], entry["date"]), reverse=True)


def change_problems(course: Course) -> list[str]:
    """Return what is wrong in the `changes` of the blocks of this course.

    Every version above 1 needs an entry: a learner who finished version 1 reads all of them.
    """
    problems: list[str] = []
    for block in course["blocks"]:
        name, version = block["id"], cast("object", block.get("version", 1))
        if not whole(version):
            # `version starts at 1` is said by the check of the block.
            continue
        found = [
            problem
            for entry in entries_of(block)
            for problem in entry_problems(entry, cast("int", version), course["languages"])
        ]
        problems += [f"{name}: changes: {problem}" for problem in found]
        if found:
            continue
        entries = changes_of(block)
        told = {entry["version"] for entry in entries}
        problems += [
            f"{name}: version {number} has no entry in `changes`: say what it changed"
            for number in range(2, cast("int", version) + 1)
            if number not in told
        ]
        # The day tells which version an old done mark without a version belongs to.
        days = [entry["date"] for entry in reversed(entries)]
        if days != sorted(days):
            problems.append(f"{name}: changes: a later version has an earlier date")
    return problems


def kind_badge(kind: str, lang: str) -> str:
    """Return the kind of a change and what a learner does about it."""
    say = words("news", lang)
    return f'<span class="ui-badge">{say[kind]}</span> <em>{say[f"{kind}_do"]}</em>'


def change_text(change: Change, lang: str) -> str:
    """Return the sentence of a change as HTML."""
    return sentence_html(change["text"].get(lang, ""))


def history_section(changes: list[Change], lang: str) -> str:
    """Return the versions of a block, closed at first; empty when it has none to name."""
    if not changes:
        return ""
    say = words("news", lang)
    items = "".join(
        (
            f"<li><strong>{say['version'].format(number=change['version'])}</strong>"
            f' <time datetime="{change["date"]}">{change["date"]}</time>'
            f" {kind_badge(change['kind'], lang)}<br>{change_text(change, lang)}</li>"
        )
        for change in changes
    )
    return (
        f'<details class="history"><summary>{say["history"]}</summary>\n'
        f'<ul class="changes">{items}</ul></details>\n'
    )


def updated_box(changes: list[Change], lang: str) -> str:
    """Return the box "updated since you finished it"; the script shows it and its entries."""
    if not any(change["version"] > 1 for change in changes):
        return ""
    say = words("news", lang)
    items = "".join(
        (
            f'<li data-version="{change["version"]}" hidden>{kind_badge(change["kind"], lang)}<br>'
            f"{change_text(change, lang)}</li>"
        )
        for change in changes
    )
    return (
        '<section id="updated" class="ui-card" aria-labelledby="updated-title" hidden>\n'
        f'<p id="updated-title"><strong>{say["updated"]}</strong></p>\n'
        f'<ul class="changes">{items}</ul>\n<p>{say["kept"]}</p>\n'
        f'<p><button type="button" class="ui-chip">{say["seen"]}</button></p>\n</section>\n'
    )


def updated_badge(lang: str) -> str:
    """Return the badge of a block that changed since the learner finished it; hidden at first."""
    return f'<span class="ui-badge updated" hidden>{words("news", lang)["badge"]}</span>'


def news_card(lang: str) -> str:
    """Return the card of the first page that leads to "What is new"."""
    say = words("news", lang)
    return (
        f'<section class="ui-card"><h2>{say["news"]}</h2>\n'
        f'<p id="updated-count" data-count="{html.escape(say["count"])}" hidden></p>\n'
        f'<p><a href="news.{lang}.html">{say["all"]}</a></p></section>\n'
    )
