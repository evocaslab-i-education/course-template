"""Find a lesson or a quiz that already shows the answer of an exercise.

A public course holds no solutions, so there is nothing to compare a sample with. The tests know a
right answer, though: every code that a block shows (fences, code spans of more than one word,
texts in Python code, the quiz) is put in the place of each exercise, and the block's own tests
run. What passes is an answer that the learner can copy.

An answer is a text for a function without arguments that returns `str` (a query, a page), else
the last function of a Python code with as many arguments. Not looked at: Rust, methods, an answer
spread over several places, and tests that start the exercise as a program. The learner reads the
page before the exercise, so a hit in the block itself counts; other blocks are not looked at.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import tempfile
from pathlib import Path, PurePosixPath
from typing import NamedTuple, cast

from course_exercises import Exercise, exercise_tests, exercises
from course_map import load
from course_markdown import QUIZ_FILE
from course_quiz import parse_quiz
from course_samples import GUARD, environment, run
from course_study import local_files
from markdown_it import MarkdownIt

PYTEST = ["uv", "run", "pytest"]
PLUGIN = Path(__file__).parent / "course_answers_plugin.py"
# A shown loop may never end.
SECONDS = 300


class Shown(NamedTuple):
    """A code that a block shows, and where."""

    place: str
    code: str


class Answers(NamedTuple):
    """What was found, which blocks could not be tried, and how many exercises were."""

    warnings: list[str]
    skipped: list[str]
    tried: int


def statements(code: str) -> list[str]:
    """Return a code, and its parts when it holds several statements that end with `;`."""
    parts = [part.strip() for part in re.split(r"(?<=;)[ \t]*(?:--[^\n]*)?\n", code)]
    return [code.strip(), *(parts if len(parts) > 1 else [])]


def texts_in(code: str) -> list[str]:
    """Return the texts of more than one word in a Python code."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return []
    return [
        node.value.strip()
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and " " in node.value
    ]


def in_markdown(name: str, text: str) -> list[Shown]:
    """Return the codes of a Markdown text."""
    found: list[Shown] = []
    for token in MarkdownIt("commonmark").parse(text):
        place = f"{name}: line {token.map[0] + 1}" if token.map else name
        if token.type in {"fence", "code_block"}:
            codes = [*statements(token.content), *texts_in(token.content)]
        else:
            spans = [one.content for one in token.children or [] if one.type == "code_inline"]
            codes = [span for span in spans if " " in span]
        found += [Shown(place, code) for code in codes]
    return found


def in_quiz(content: bytes, languages: list[str]) -> list[Shown]:
    """Return the codes of a quiz: its code, and the code in its questions and answers."""
    quiz, _ = parse_quiz(content, languages)
    found: list[Shown] = []
    for question in quiz.questions if quiz else []:
        place = f"{QUIZ_FILE}: {question.id}"
        texts = [*question.prompt.values(), *question.model.values(), *question.why.values()]
        for choice in question.choices:
            texts += [*choice.text.values(), *choice.why.values()]
        codes = [*statements(question.code), *texts_in(question.code), "\n".join(question.lines)]
        codes += [shown.code for text in texts for shown in in_markdown("", text)]
        found += [Shown(place, code) for code in codes]
    return found


def shown_codes(files: dict[str, bytes], languages: list[str]) -> list[Shown]:
    """Return each code that a block shows once, with its first place."""
    found = [
        shown
        for name, content in files.items()
        if PurePosixPath(name).suffix == ".md"
        for shown in in_markdown(name, content.decode("utf-8"))
    ]
    if QUIZ_FILE in files:
        found += in_quiz(files[QUIZ_FILE], languages)
    first: dict[str, Shown] = {}
    for shown in found:
        if shown.code:
            _ = first.setdefault(shown.code, shown)
    return list(first.values())


def results(
    root: Path, tests: list[str], codes: list[str], items: list[Exercise]
) -> list[tuple[str, int, bool]] | str:
    """Run the tests with each code; return (exercise, code or -1, passed), or what went wrong."""
    with tempfile.TemporaryDirectory(prefix="course-answers-") as name:
        folder = Path(name)
        _ = shutil.copy(PLUGIN, folder)
        _ = (folder / "sitecustomize.py").write_text(GUARD, encoding="utf-8")
        asked = {
            "codes": codes,
            "exercises": {
                item.number: [PurePosixPath(item.file).stem, item.name] for item in items
            },
        }
        _ = (folder / "asked.json").write_text(json.dumps(asked), encoding="utf-8")
        options = ["--runxfail", "-q", "--tb=no", "--color=no", "-p", "no:cacheprovider"]
        arguments = [*PYTEST, *options, "--maxfail=0", "-p", PLUGIN.stem, *tests]
        env = environment(root, folder) | {"COURSE_ANSWERS": str(folder)}
        output, stopped = run(arguments, root, env, SECONDS)
        written = folder / "results.json"
        if stopped or not written.is_file():
            lines = output.strip().splitlines() or ["no output"]
            return stopped or lines[-1]
        rows = cast("list[tuple[str, int, bool]]", json.loads(written.read_text(encoding="utf-8")))
        return rows or "no test ran"


def solved_by(rows: list[tuple[str, int, bool]]) -> dict[int, list[int]]:
    """Return the codes that pass every test of an exercise which fails as it is."""
    passed: dict[tuple[int, int], bool] = {}
    for number, at, good in rows:
        key = int(number), at
        passed[key] = passed.get(key, True) and good
    found: dict[int, list[int]] = {}
    for (number, at), good in passed.items():
        if good and at >= 0 and not passed.get((number, -1), True):
            found.setdefault(number, []).append(at)
    return found


def shown_answers(root: Path) -> Answers:
    """Try what each block shows as the answer of its exercises."""
    root = root.resolve()
    course = load(root)
    warnings: list[str] = []
    skipped: list[str] = []
    tried = 0
    for block in course["blocks"]:
        name = block["id"]
        files = local_files(root, name)
        items = [
            item
            for item in exercises(files)[0]
            if item.file.endswith(".py") and not item.owner and not item.solved
        ]
        tests = [f"blocks/{name}/{one}" for one in exercise_tests(files) if one.endswith(".py")]
        shown = shown_codes(files, course["languages"])
        if not (items and tests and shown):
            continue
        rows = results(root, tests, [one.code for one in shown], items)
        if isinstance(rows, str):
            skipped.append(f"{name}: not tried: {rows}")
            continue
        tried += len(items)
        names = {item.number: item.name for item in items}
        for number, places in sorted(solved_by(rows).items()):
            where = ", ".join(dict.fromkeys(shown[at].place for at in places))
            warnings.append(f"{name}: exercise {number} ({names[number]}) is answered by {where}")
    return Answers(warnings, skipped, tried)
