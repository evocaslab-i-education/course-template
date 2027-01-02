"""Name a translation that is older than the text it was made from, by content, never by file dates.

`course.py translated ru intro` says "the Russian texts of this block follow the source now" and
writes the digest of each source text into `translations.yaml` of the course:

    format: translations/1
    ru:
      "blocks/intro/uk.md": "0123456789ab"

The source is the `language` of the course. `check` compares: a source that changed since then gets
a warning until somebody has looked at the translation and recorded it again. Only a language that
stands in the file is looked at. A YAML file (course.yaml, a quiz) counts by its texts in the source
language, not by code or other keys. Not looked at: texts inside of code, such as the mark `why`.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, cast

import yaml
from course_markdown import QUIZ_FILE
from course_pictures import PICTURES_FILE
from course_steps import STEPS_FILE
from course_tasks import TASK_FILE

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from course_map import Course

RECORD = "translations.yaml"
FORMAT = "translations/1"
COURSE_FILE = "course.yaml"
HEAD = "# Written by `course.py translated`: the source text that each translation follows.\n"
YAML_FILES = {QUIZ_FILE, PICTURES_FILE, STEPS_FILE}

# The digest of each source file, by its path in the course.
type Digests = dict[str, str]


def texts(value: object, lang: str) -> Iterator[str]:
    """Yield the texts that stand under the key of a language, at any depth."""
    if isinstance(value, list):
        for item in cast("list[object]", value):
            yield from texts(item, lang)
    elif isinstance(value, dict):
        for key, item in cast("dict[object, object]", value).items():
            if key == lang and isinstance(item, str):
                yield item.strip()
            # The course's own list of avoided words is no text to translate.
            elif key != "terms":
                yield from texts(item, lang)


def digest(file: Path, lang: str) -> str:
    """Return a short digest of what a file says in the source language."""
    text = file.read_text(encoding="utf-8")
    if file.suffix == ".yaml":
        text = json.dumps(list(texts(cast("object", yaml.safe_load(text)), lang)))
    lines = "\n".join(line.rstrip() for line in text.strip().splitlines())
    return hashlib.sha256(lines.encode()).hexdigest()[:12]


def sources(root: Path, course: Course) -> dict[str, list[Path]]:
    """Return the files with source texts: course.yaml under its name, others under their block."""
    lang = course["language"]
    found = {COURSE_FILE: [root / COURSE_FILE]}
    for block in course["blocks"]:
        found[block["id"]] = [
            file
            for file in sorted((root / "blocks" / block["id"]).glob("*"))
            if file.name in YAML_FILES
            or TASK_FILE.match(file.name)
            or f".{file.name}".endswith(f".{lang}.md")
        ]
    return found


def read_record(root: Path) -> tuple[dict[str, Digests], list[str]]:
    """Return (the recorded digests per language, problems of the file)."""
    file = root / RECORD
    if not file.is_file():
        return {}, []
    try:
        data = cast("object", yaml.safe_load(file.read_text(encoding="utf-8")))
    except yaml.YAMLError as error:
        return {}, [f"{RECORD}: {' '.join(str(error).split())}"]
    values = cast("dict[str, object]", data) if isinstance(data, dict) else {}
    if values.get("format") != FORMAT:
        return {}, [f"{RECORD}: `format` is not {FORMAT}"]
    found = {lang: given for lang, given in values.items() if lang != "format"}
    wrong = [lang for lang, given in found.items() if not isinstance(given, dict)]
    if wrong:
        return {}, [f"{RECORD}: {lang}: not a list of files with digests" for lang in wrong]
    return cast("dict[str, Digests]", found), []


def translation_problems(root: Path, course: Course) -> tuple[list[str], list[str]]:
    """Return (errors, warnings): a broken record, and each translation that is older."""
    record, errors = read_record(root)
    own = course["language"]
    warnings: list[str] = []
    for lang, known in record.items():
        for name, files in sources(root, course).items():
            for file in files:
                was = known.get(file.relative_to(root).as_posix())
                if was == digest(file, own):
                    continue
                place = "" if name == COURSE_FILE else f"{name}/"
                if file.suffix == ".yaml":
                    fault = "are older than" if was else "are not recorded as made from"
                    said = f"{file.name}: the {lang} texts {fault} the {own} ones"
                else:
                    fault = "older than" if was else "not recorded as made from"
                    other = f"{file.name.removesuffix(f'{own}.md')}{lang}.md"
                    said = f"{other}: {fault} {file.name}"
                warnings.append(f"{place}{said}; compare, then run `translated {lang} {name}`")
    return errors, warnings


def record_translation(root: Path, course: Course, lang: str, names: list[str]) -> int:
    """Write that the texts of these blocks follow their source now; return how many files."""
    record, problems = read_record(root)
    if lang == course["language"] or lang not in course["languages"]:
        problems.append(f"translated: {lang} is not a language that this course is translated into")
    known = sources(root, course)
    problems += [f"translated: no block {name}" for name in names if name not in known]
    if problems:
        raise SystemExit("\n".join(problems))
    paths = {file.relative_to(root).as_posix(): file for files in known.values() for file in files}
    # What is gone from the course leaves the record too.
    kept = {path: old for path, old in record.get(lang, {}).items() if path in paths}
    new = [file for name in names for file in known[name]]
    for file in new:
        kept[file.relative_to(root).as_posix()] = digest(file, course["language"])
    record[lang] = dict(sorted(kept.items()))
    lines = [f"format: {FORMAT}"]
    for code, known_texts in record.items():
        lines.append(f"{code}:" if known_texts else f"{code}: {{}}")
        # Quoted: a digest of digits only would come back as a number.
        lines += [f"  {json.dumps(path)}: {json.dumps(old)}" for path, old in known_texts.items()]
    _ = (root / RECORD).write_text(HEAD + "\n".join(lines) + "\n", encoding="utf-8")
    return len(new)
