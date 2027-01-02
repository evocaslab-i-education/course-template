"""`readable`: what a reader sees who opens the course on GitHub, not on its site.

GitHub shows a picture link as a link to YAML, so it is pointed at a page with the picture in words,
`pictures-<lang>.md`. The README gets a few lines the course map already knows: free, how long, may
I use it in my class. Nothing here needs an edit by hand; `check` says when to run it again.
"""

from __future__ import annotations

import html
import re
from typing import TYPE_CHECKING

from course_map import LICENCE_URLS, load_all, words
from course_pictures import PICTURES_FILE, parse_pictures
from course_study import local_files

if TYPE_CHECKING:
    from pathlib import Path

    from course_map import Course

BEGIN = "<!-- facts:begin (written by tools/course.py readable; do not edit) -->"
END = "<!-- facts:end -->"
FACTS = re.compile(rf"{re.escape(BEGIN)}.*?{re.escape(END)}", re.DOTALL)
COMMAND = "uv run --script tools/course.py readable"
# The sentence the template wrote into AGENTS.md of every course.
STOCK = "No solutions to exercises here: they live in a private teacher repo."
PLAIN = "No solutions to exercises here."


def words_page(name: str, files: dict[str, bytes], languages: list[str], lang: str) -> str:
    """Return the page of the pictures of a block in words; empty when the text shows none."""
    pictures, _ = parse_pictures(files[PICTURES_FILE], languages)
    text = files.get(f"{lang}.md", b"").decode("utf-8")
    link = rf"^\[([^\[\]]+)\]\(pictures(?:-{lang}\.md|\.yaml)#([a-z0-9-]+)\)"
    shown = [(found[1], found[2]) for found in re.finditer(link, text, re.MULTILINE)]
    say = words("pictures", lang)
    parts = [
        f'<a id="{one}"></a>\n\n**{caption}**\n\n'
        + html.escape(pictures[one].words[lang].strip(), quote=False)
        for caption, one in shown
        if one in pictures and lang in pictures[one].words
    ]
    if not parts:
        return ""
    head = f"<!-- Written by tools/course.py readable from {name}/{PICTURES_FILE}; do not edit. -->"
    return (
        "\n\n".join([head, "<!-- markdownlint-disable MD033 -->", f"# {say['words']}", *parts])
        + "\n"
    )


def picture_files(root: Path, course: Course) -> dict[Path, str]:
    """Return the lesson texts and word pages as they should be."""
    found: dict[Path, str] = {}
    for block in course["blocks"]:
        files = local_files(root, block["id"])
        if PICTURES_FILE not in files:
            continue
        folder = root / "blocks" / block["id"]
        for lang in course["languages"]:
            page = words_page(block["id"], files, course["languages"], lang)
            if not page:
                continue
            found[folder / f"pictures-{lang}.md"] = page
            text = files[f"{lang}.md"].decode("utf-8")
            found[folder / f"{lang}.md"] = re.sub(
                r"^(\[[^\[\]]+\]\()pictures\.yaml(#[a-z0-9-]+\))",
                rf"\g<1>pictures-{lang}.md\2",
                text,
                flags=re.MULTILINE,
            )
    return found


def facts(course: Course) -> str:
    """Return the lines of the README about price, time and reuse, in every language."""
    minutes = [block.get("minutes") for block in course["blocks"]]
    total = sum(one for one in minutes if one) if all(minutes) else 0
    licence = course.get("licence", "")
    url = LICENCE_URLS.get(licence)
    lines: list[str] = []
    for lang in course["languages"]:
        say = words("readable", lang)
        time = say["about"].format(minutes=total) if total else say["unmeasured"]
        line = say["free"].format(lessons=len(course["blocks"]), time=time)
        if url and (authors := course.get("authors")):
            line += " " + say["class"].format(authors=authors, licence=f"[{licence}]({url})")
        lines.append(line)
    return "\n\n".join([BEGIN, *lines, END])


def readme_text(text: str, course: Course) -> str:
    """Put the facts before the first section, or refresh them where they stand."""
    block = facts(course)
    if FACTS.search(text):
        return FACTS.sub(lambda _: block, text)
    head, mark, rest = text.partition("\n## ")
    return f"{head.rstrip()}\n\n{block}\n{mark}{rest}"


def wanted(root: Path) -> dict[Path, str]:
    """Return every file `readable` owns a part of, as it should be."""
    course = load_all(root)[""]
    found = picture_files(root, course)
    readme = root / "README.md"
    if readme.is_file():
        found[readme] = readme_text(readme.read_text(encoding="utf-8"), course)
    agents = root / "AGENTS.md"
    if agents.is_file():
        found[agents] = agents.read_text(encoding="utf-8").replace(STOCK, PLAIN)
    return found


def readable(root: Path, *, write: bool) -> list[str]:
    """Return the files that are not as they should be; with `write`, make them so."""
    stale: list[str] = []
    for file, text in wanted(root).items():
        if file.is_file() and file.read_text(encoding="utf-8") == text:
            continue
        stale.append(file.relative_to(root).as_posix())
        if write:
            _ = file.write_text(text, encoding="utf-8")
    return stale


def readable_problems(root: Path, course: Course) -> tuple[list[str], list[str]]:
    """Return (errors, warnings): a false word page is an error; only a public course is warned."""
    stale = readable(root, write=False)
    # A course that already links a word page has to keep it true.
    linked = [
        name
        for name in stale
        if re.search(r"pictures-[a-z]+\.md$", name) and (root / name).is_file()
    ]
    errors = [f"{name}: stale, run `{COMMAND}`" for name in linked]
    rest = [name for name in stale if name not in linked]
    if course.get("visibility") != "public" or not rest:
        return errors, []
    return errors, [f"{', '.join(rest)}: not readable on GitHub yet, run `{COMMAND}`"]
