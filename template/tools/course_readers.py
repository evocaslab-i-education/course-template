"""What a second reader of a lesson trips over, as warnings of `check`.

- The task of an exercise stands on the page in every language: in a section for exercises (the
  first words of its heading, `kinds.exercise` of the word files) its function stands in
  backticks, or its number starts a list item or follows "Exercise"; for the only exercise of a
  block a word in backticks of its docstring is enough. Whether the words there tell the task,
  only a reader can say.
- An exercise that is not solved never ends as a yellow pass: a test is marked `xfail` for
  `NotImplementedError` only (one to fix needs more), and a command of a lesson that runs such
  tests by file, or all of them, has `--runxfail`; `pytest blocks/<block>` passes. Rust shows an
  unsolved one as ignored and is not looked at.
- A link to another repository of the course's owner says beside it whether everybody can open it,
  when `visibility` in the lock does not say "public". Nothing is asked from the network.
- The code of a block uses only skills that it or its `requires` teach. A skill is known by the
  words in capitals of its name ("Queries with SELECT") and by `skill_signs` of course.yaml.

The shown answers of exercises are found by running them: course_answers.py.
"""

from __future__ import annotations

import ast
import re
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, cast

from course_exercises import Exercise, exercise_tests, exercises
from course_feedback import repository
from course_look import kind_of
from course_map import Block, Course, Courses, closure, find_block, words
from course_markdown import headings
from course_study import local_files
from markdown_it import MarkdownIt

if TYPE_CHECKING:
    from pathlib import Path

SPAN = re.compile(r"`([^`\n]+)`")
ITEM = re.compile(r"^ {0,3}(\d+)[.)]\s", re.MULTILINE)
TEST = re.compile(r"test_exercise_(\d+)(?!\d)")
CAPITALS = re.compile(r"\b[A-Z]{4,}\b")
WORD = re.compile(r"\w+")
GITHUB = re.compile(r"github\.com[/:]([A-Za-z0-9-]+)/([A-Za-z0-9._-]*[A-Za-z0-9_-])")


def matches(pattern: re.Pattern[str], text: str) -> list[str]:
    """Return each match of a pattern: its first group, or all of it without groups."""
    at = min(pattern.groups, 1)
    return [match[at] for match in pattern.finditer(text)]


def fences(text: str) -> list[str]:
    """Return the code blocks of a text."""
    tokens = MarkdownIt("commonmark").parse(text)
    return [token.content for token in tokens if token.type in {"fence", "code_block"}]


def exercise_parts(text: str, lang: str) -> str:
    """Return the sections for exercises, with what stands deeper, without code blocks."""
    kept: list[str] = []
    inside = 0
    for level, title, lines in headings(text):
        if inside and level <= inside:
            inside = 0
        if not inside and level and kind_of("kinds", title, lang) == "exercise":
            inside = level
        if inside:
            kept += [title, *lines]
    # A fence in a list item is indented.
    return re.sub(r"^ *(`{3,}|~{3,}).*?^ *\1", "", "\n".join(kept), flags=re.MULTILINE | re.DOTALL)


def code_words(files: dict[str, bytes], item: Exercise) -> set[str]:
    """Return the words in backticks of the docstring of a Python exercise."""
    if not item.file.endswith(".py"):
        return set()
    return {
        word
        for node in ast.walk(ast.parse(files[item.file]))
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == item.name
        for word in matches(SPAN, ast.get_docstring(node) or "")
    }


def untold(files: dict[str, bytes], found: list[Exercise], text: str, lang: str) -> list[int]:
    """Return the exercises whose task is not on the page of a language."""
    part = exercise_parts(text, lang)
    told = {int(number) for number in matches(ITEM, part)}
    calls = "|".join(re.escape(one.strip()) for one in words("kinds", lang)["exercise"].split("|"))
    # `Exercise 1`, `Exercises 1 and 2`.
    called = re.finditer(rf"\b(?:{calls})\s+(\d+)(?:\s*(?:,|\w+)\s*(\d+))?", part)
    told |= {int(number) for match in called for number in (match[1], match[2]) if number}
    spans = set(matches(SPAN, part))
    named = {word for span in spans for word in matches(WORD, span)}
    # The only task of a block needs no name and no number.
    if len(found) == 1 and code_words(files, found[0]) & spans:
        return []
    return sorted(
        item.number for item in found if item.number not in told and item.name not in named
    )


def too_wide(mark: ast.expr) -> bool | None:
    """Say whether an `xfail` mark also takes a wrong answer; None for another expression."""
    call = mark if isinstance(mark, ast.Call) else None
    if not ast.unparse(call.func if call else mark).endswith("mark.xfail"):
        return None
    raised = (
        next((key.value for key in call.keywords if key.arg == "raises"), None) if call else None
    )
    return raised is None or ast.unparse(raised) != "NotImplementedError"


def marked_tests(text: str) -> dict[int, bool]:
    """Return the exercises with a test marked `xfail`, and whether a mark takes a wrong answer."""
    found: dict[int, bool] = {}
    tree = ast.parse(text)
    names = {
        target.id: node.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        number = TEST.match(node.name)
        for mark in node.decorator_list if number else []:
            value = names.get(mark.id, mark) if isinstance(mark, ast.Name) else mark
            wide = too_wide(value)
            if number and wide is not None:
                found[int(number[1])] = found.get(int(number[1]), False) or wide
    return found


def yellow_command(line: str, block: str, tests: set[str]) -> bool:
    """Say whether a command runs these tests of a block and leaves the marks on."""
    parts = line.removeprefix("$ ").split("#")[0].split()
    if "--runxfail" in parts or parts[:1] == ["#"]:
        return False
    if parts[:3] == ["uv", "run", "pytest"]:
        parts = parts[3:]
    elif parts[:1] == ["pytest"]:
        parts = parts[1:]
    else:
        return False
    paths = [part.partition("::")[0].rstrip("/") for part in parts if "/" in part or part == block]
    # `pytest blocks/<block>` is the usual line of a lesson, solved exercises included: no warning.
    runs = {"blocks"} | {f"blocks/{block}/{test}" for test in tests}
    return not paths or any(path in runs for path in paths)


def yellow(
    block: str, files: dict[str, bytes], found: list[Exercise], texts: dict[str, str]
) -> list[str]:
    """Return where an exercise that is not solved ends as `xfailed`."""
    warnings: list[str] = []
    marked: set[str] = set()
    fix = {item.number for item in found if item.fix}
    for name in exercise_tests(files):
        if PurePosixPath(name).suffix != ".py":
            continue
        tests = marked_tests(files[name].decode("utf-8"))
        if tests:
            marked.add(name)
        wide = [
            str(number) for number, takes in sorted(tests.items()) if takes and number not in fix
        ]
        if wide:
            ends = f"a wrong answer to exercise {', '.join(wide)} ends as `xfailed`"
            way_out = "mark it `xfail(raises=NotImplementedError)`"
            warnings.append(f"{block}/{name}: {ends}: {way_out}")
    if not marked:
        return warnings
    for lang, text in texts.items():
        lines = [line.strip() for code in fences(text) for line in code.splitlines()]
        shown = [line for line in dict.fromkeys(lines) if yellow_command(line, block, marked)]
        if shown:
            ends = f"`{'`, `'.join(shown)}` shows an exercise that is not solved as `xfailed`"
            way_out = "add `--runxfail`, or use `course.py check`"
            warnings.append(f"{block}/{lang}.md: {ends}: {way_out}")
    return warnings


def unclear_links(root: Path, courses: Courses, block: str, texts: dict[str, str]) -> list[str]:
    """Return the links to courses that may be closed, without a word about it."""
    course = courses[""]
    own = repository(root, course)
    used = {key.partition("@")[0]: source for key, source in courses.items() if key}
    # Who reads a link of a course to itself has the course.
    here = own.lower() if own else ""
    owner = own.partition("/")[0] if own else ""
    warnings: list[str] = []
    for lang, text in texts.items():
        said = words("access", lang)
        stems = "|".join(re.escape(one.strip()) for one in "|".join(said.values()).split("|"))
        unclear: list[str] = []
        for paragraph in re.split(r"\n\s*\n", text):
            links = [
                f"{found[1]}/{found[2].removesuffix('.git')}"
                for found in GITHUB.finditer(paragraph)
            ]
            # The words of an address say nothing to the reader.
            prose = re.sub(r"https?://[^\s)>`]+", "", paragraph)
            if links and not re.search(rf"\b(?:{stems})", prose, re.IGNORECASE):
                unclear += [
                    link
                    for link in links
                    if (link in used or link.partition("/")[0] == owner)
                    and link.lower() != here
                    and (link not in used or used[link].get("visibility") != "public")
                ]
        silent = "does not say whether everybody can open it"
        way_out = 'write "public" or "private" beside it'
        warnings += [
            f"{block}/{lang}.md: the link to {link} {silent}: {way_out}"
            for link in dict.fromkeys(unclear)
        ]
    return warnings


def signs(course: Course) -> tuple[dict[str, set[str]], list[str]]:
    """Return the words in code that show a skill, and what is wrong in `skill_signs`."""
    named = course.get("skills", {})
    found = {
        skill: {word for title in titles.values() for word in matches(CAPITALS, title)}
        for skill, titles in named.items()
    }
    given = cast("object", course.get("skill_signs", {}))
    if not isinstance(given, dict):
        return found, ["course.yaml: skill_signs is not a list of words per skill"]
    problems: list[str] = []
    for skill, listed in cast("dict[str, object]", given).items():
        if skill not in named:
            problems.append(f"course.yaml: skill_signs: no block provides {skill}")
        elif not isinstance(listed, list):
            problems.append(f"course.yaml: skill_signs: {skill} is not a list of words")
        else:
            found[skill] |= {str(word) for word in cast("list[object]", listed)}
    return found, problems


def early_skills(courses: Courses, block: str, code: str, known: dict[str, set[str]]) -> list[str]:
    """Return the skills that the code of a block uses before anything teaches them."""
    nodes = closure(courses, [block])
    taught = {
        skill for node in nodes for skill in cast("Block", find_block(courses, node))["provides"]
    }
    warnings: list[str] = []
    for skill, listed in known.items():
        used = [
            word
            for word in sorted(listed)
            if re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", code)
        ]
        if used and skill not in taught:
            teachers = [
                other["id"] for other in courses[""]["blocks"] if skill in other["provides"]
            ]
            uses = f"its code uses `{'`, `'.join(used)}`"
            taught_by = f"the skill {skill} of the block {', '.join(teachers)}"
            warnings.append(f"{block}: {uses}, {taught_by}, which it does not require")
    return warnings


def reader_warnings(root: Path, courses: Courses) -> list[str]:
    """Return what the readers of the lessons would report."""
    course = courses[""]
    known, warnings = signs(course)
    for entry in course["blocks"]:
        block = entry["id"]
        files = local_files(root, block)
        texts = {
            lang: files[f"{lang}.md"].decode("utf-8")
            for lang in course["languages"]
            if f"{lang}.md" in files
        }
        found = exercises(files)[0]
        for lang, text in texts.items():
            numbers = untold(files, found, text, lang)
            if numbers:
                task = f"the task of exercise {', '.join(map(str, numbers))}"
                warnings.append(f"{block}/{lang}.md: {task} is not on the page, only in the code")
        warnings += yellow(block, files, found, texts)
        warnings += unclear_links(root, courses, block, texts)
        code = [part for text in texts.values() for part in fences(text)]
        code += [files[name].decode("utf-8") for name in {item.file for item in found}]
        warnings += early_skills(courses, block, "\n".join(code), known)
    return warnings
