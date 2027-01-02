"""Prove that the tests of an exercise refuse the wrong answers people give, and say why.

`mistakes.yaml` of a block holds wrong answers only: the number of an exercise, the mistake in
words, and the body of the function with that mistake. It stands in the block, so it goes where the
block goes:

    format: mistakes/1
    exercises:
      1:
        the reader gets no space: |
          return "Hello," + name

Each body is put into a copy of the course and the tests of the exercises run there, once for the
first mistake of every exercise, once for the second, and so on. A mistake is refused well when one
test of its exercise fails and says why in every language of the course: by the mark `why`
(course_why.py), in its own message, or in what it prints. The tool knows a printed language by its
letters, so of two languages with the same letters only the mark counts.

`--right FILE` turns it round: right answers in another style, which must pass. The file has the
blocks as its first level and stays outside of git. Not looked at: Rust, and an exercise whose test
fails because of another exercise of the same block.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import tempfile
import textwrap
from pathlib import Path
from typing import NamedTuple, cast

import yaml
from course_exercises import MISTAKES_FILE, PYTHON_MARK, exercise_tests, exercises
from course_map import load, words
from course_samples import GUARD, environment, run
from course_study import local_files

FORMAT = "mistakes/1"
PYTEST = ["uv", "run", "pytest"]
PLUGIN = Path(__file__).parent / "course_mistakes_plugin.py"
LEAST = 2
SECONDS = 300
# Fewer words in a line are a name or a value, not a reason.
SENTENCE = 3
CYRILLIC = re.compile(r"[\u0400-\u04ff]+")
LATIN = re.compile(r"[a-z]+", re.IGNORECASE)
LEFT_OUT = shutil.ignore_patterns(".*", "__pycache__", "build", "node_modules", "target")

# A block and the number of an exercise.
type Place = tuple[str, int]
# The answers of each exercise: what they are, and the body of the function.
type Answers = dict[Place, dict[str, str]]


class Tried(NamedTuple):
    """What was found, and how many answers were tried."""

    warnings: list[str]
    answers: int


def answers_of(block: str, given: object) -> tuple[Answers, list[str]]:
    """Return the answers of a block, and what cannot be read in them."""
    found: Answers = {}
    problems: list[str] = []
    if not isinstance(given, dict):
        return found, [f"{block}: the answers are not a list per exercise"]
    for number, listed in cast("dict[object, object]", given).items():
        if not isinstance(number, int) or not isinstance(listed, dict):
            problems.append(f"{block}: exercise {number}: write `<what is wrong>: |` and the code")
            continue
        bodies = cast("dict[object, object]", listed)
        found[block, number] = {str(name): str(body) for name, body in bodies.items()}
    return found, problems


def recorded(block: str, files: dict[str, bytes]) -> tuple[Answers, list[str]]:
    """Return the wrong answers that a block records."""
    if MISTAKES_FILE not in files:
        return {}, []
    try:
        data = cast("object", yaml.safe_load(files[MISTAKES_FILE]))
    except (yaml.YAMLError, UnicodeDecodeError):
        return {}, [f"{block}/{MISTAKES_FILE}: cannot be read"]
    known = cast("dict[str, object]", data) if isinstance(data, dict) else {}
    if known.get("format") != FORMAT:
        return {}, [f"{block}/{MISTAKES_FILE}: starts with `format: {FORMAT}`"]
    return answers_of(block, known.get("exercises"))


def with_answer(source: str, number: int, body: str) -> str | None:
    """Return a file with `body` in the function of an exercise, or None without the exercise."""
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        mark = PYTHON_MARK.match(ast.get_docstring(node) or "")
        if mark and int(mark[1]) == number:
            lines = source.split("\n")
            code = textwrap.indent(body.rstrip(), " " * node.body[0].col_offset)
            return "\n".join([*lines[: node.body[0].end_lineno], code, *lines[node.end_lineno :]])
    return None


def put_in_place(copy: Path, place: Place, body: str) -> str:
    """Write an answer into the copy; return why it cannot be, or an empty string."""
    block, number = place
    for item in exercises(local_files(copy, block))[0]:
        if item.number != number or not item.file.endswith(".py"):
            continue
        file = copy / "blocks" / block / item.file
        try:
            changed = with_answer(file.read_text(encoding="utf-8"), number, body)
            _ = ast.parse(changed or "")
        except SyntaxError as error:
            return f"is no Python ({error.msg})"
        if changed is not None:
            _ = file.write_text(changed, encoding="utf-8")
            return ""
    return "has no exercise in the block"


def say(root: Path, picked: dict[Place, str]) -> tuple[dict[Place, list[str] | str], str]:
    """Run the tests with one answer per exercise; return what the failed ones say.

    A text in the place of the list says why an answer could not be tried. The second value says
    why the run was stopped.
    """
    with tempfile.TemporaryDirectory(prefix="course-mistakes-") as name:
        folder = Path(name).resolve()
        copy = folder / "course"
        _ = shutil.copytree(root, copy, ignore=LEFT_OUT)
        _ = shutil.copy(PLUGIN, folder)
        _ = (folder / "sitecustomize.py").write_text(GUARD, encoding="utf-8")
        found: dict[Place, list[str] | str] = {}
        for place, body in picked.items():
            problem = put_in_place(copy, place, body)
            if problem:
                found[place] = problem
        blocks = dict.fromkeys(block for block, _ in picked)
        tests = [
            f"blocks/{block}/{one}"
            for block in blocks
            for one in exercise_tests(local_files(copy, block))
            if one.endswith(".py")
        ]
        if not tests:
            return found, "no tests"
        written = folder / "results.jsonl"
        options = ["--runxfail", "-q", "--tb=no", "--color=no", "-p", "no:cacheprovider"]
        arguments = [*PYTEST, *options, "--maxfail=0", "-p", PLUGIN.stem, *tests]
        env = environment(root, folder) | {"COURSE_MISTAKES": str(written)}
        output, stopped = run(arguments, copy, env, SECONDS)
        if not written.is_file():
            return found, stopped or (output.strip().splitlines() or ["no output"])[-1]
        for line in written.read_text(encoding="utf-8").splitlines():
            block, number, passed, text = cast("tuple[str, int, bool, str]", json.loads(line))
            texts = found.setdefault((block, number), [])
            if isinstance(texts, list) and not passed:
                texts.append(text)
        return found, stopped


def is_cyrillic(lang: str) -> bool:
    """Say whether a language is written in Cyrillic letters."""
    return CYRILLIC.search(words("run", lang)["why"]) is not None


def tells(text: str, lang: str, *, by_letters: bool) -> bool:
    """Say whether a text gives a reason in a language: by the mark, else by its letters."""
    label = re.escape(words("run", lang)["why"])
    if re.search(rf"^{label}: \S", text, re.MULTILINE):
        return True
    own, other = (CYRILLIC, LATIN) if is_cyrillic(lang) else (LATIN, CYRILLIC)
    return by_letters and any(
        len(own.findall(line)) >= max(SENTENCE, len(other.findall(line)) + 1)
        for line in text.splitlines()
    )


def untold(texts: list[str], languages: list[str]) -> list[str]:
    """Return the languages without a reason, in the failed test that tells the most."""
    letters = [is_cyrillic(lang) for lang in languages]
    missing = [
        [
            lang
            for lang in languages
            if not tells(text, lang, by_letters=letters.count(is_cyrillic(lang)) == 1)
        ]
        for text in texts
    ]
    return min(missing, key=len)


def rounds(answers: Answers) -> list[dict[Place, tuple[str, str]]]:
    """Return the first answer of every exercise, then the second of those that have one."""
    most = max((len(listed) for listed in answers.values()), default=0)
    return [
        {place: list(listed.items())[at] for place, listed in answers.items() if at < len(listed)}
        for at in range(most)
    ]


def judged(root: Path, answers: Answers, languages: list[str], *, right: bool) -> list[str]:
    """Return which answers the tests do not judge as they should."""
    warnings: list[str] = []
    for picked in rounds(answers):
        found, stopped = say(root, {place: body for place, (_, body) in picked.items()})
        for (block, number), (name, _) in picked.items():
            texts = found.get((block, number), stopped or "ran no test")
            start = f"{block}: exercise {number}: "
            if isinstance(texts, str):
                warnings.append(f"{start}`{name}` was not tried: {texts}")
            elif right and texts:
                warnings.append(f"{start}the right answer `{name}` is refused")
            elif not right and not texts:
                warnings.append(f"{start}the wrong answer `{name}` passes")
            elif not right and (missing := untold(texts, languages)):
                without = " and ".join(missing)
                warnings.append(f"{start}`{name}` is refused without a reason in {without}")
    return warnings


def mistakes(root: Path) -> Tried:
    """Try the recorded wrong answers of every block."""
    root = root.resolve()
    course = load(root)
    answers: Answers = {}
    warnings: list[str] = []
    for entry in course["blocks"]:
        block = entry["id"]
        files = local_files(root, block)
        found, problems = recorded(block, files)
        warnings += problems
        numbers = sorted(item.number for item in exercises(files)[0] if item.file.endswith(".py"))
        thin = [str(one) for one in numbers if len(found.get((block, one), {})) < LEAST]
        if thin:
            few = f"fewer than {LEAST} wrong answers in {MISTAKES_FILE}"
            warnings.append(f"{block}: exercise {', '.join(thin)}: {few}")
        answers |= found
    warnings += judged(root, answers, course["languages"], right=False)
    return Tried(warnings, sum(map(len, answers.values())))


def right_answers(root: Path, file: Path) -> Tried:
    """Try right answers in other styles, from a file outside of the course."""
    root = root.resolve()
    if file.resolve().is_relative_to(root / "blocks"):
        message = "mistakes: a file with right answers does not belong into blocks/"
        raise SystemExit(message)
    data = cast("object", yaml.safe_load(file.read_text(encoding="utf-8")))
    if not isinstance(data, dict):
        message = f"mistakes: {file} is not a list per block"
        raise SystemExit(message)
    answers: Answers = {}
    warnings: list[str] = []
    for block, given in cast("dict[object, object]", data).items():
        found, problems = answers_of(str(block), given)
        answers |= found
        warnings += problems
    warnings += judged(root, answers, load(root)["languages"], right=True)
    return Tried(warnings, sum(map(len, answers.values())))
