"""No sample of a lesson and no quiz is the answer of an exercise: the tests of the exercise say so."""

import sys
from pathlib import Path

import course
import course_answers
import pytest

EXERCISE = '''"""Your turn."""


def query() -> str:
    """Exercise 1. Return a query for the title."""
    raise NotImplementedError


def total(numbers: list[int]) -> int:
    """Exercise 2. Return the sum."""
    raise NotImplementedError
'''
TESTS = """import ex_sum_exercise
import pytest
from ex_sum_exercise import total

TODO = pytest.mark.xfail(raises=NotImplementedError)


@TODO
def test_exercise_1_query() -> None:
    assert " ".join(ex_sum_exercise.query().split()).rstrip(";") == "SELECT title FROM books"


@TODO
@pytest.mark.parametrize(("numbers", "expected"), [([1, 2], 3), ([], 0)])
def test_exercise_2_total(numbers: list[int], expected: int) -> None:
    assert total(numbers) == expected
"""
QUIZ = """format: quiz/1
questions:
  - id: which
    prompt: {en: "Which one?"}
    choices:
      - {id: a, correct: true, text: {en: "`SELECT title FROM books`"}, why: {en: "Yes."}}
      - {id: b, text: {en: "`SELECT price FROM books`"}, why: {en: "No."}}
"""


@pytest.fixture(autouse=True)
def this_python(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(course_answers, "load", lambda _: {"languages": ["en"], "blocks": [{"id": "one"}]})
    monkeypatch.setattr(course_answers, "PYTEST", [sys.executable, "-m", "pytest"])


def lesson(root: Path, text: str, **files: str) -> Path:
    """Write a course of one block with two exercises."""
    block = root / "blocks" / "one"
    block.mkdir(parents=True)
    named = {"ex_sum_exercise.py": EXERCISE, "test_ex_sum_exercise.py": TESTS, "en.md": f"# One\n\n{text}"}
    for name, content in {**named, **files}.items():
        _ = (block / name).write_text(content, encoding="utf-8")
    return root


def fence(language: str, code: str) -> str:
    return f"```{language}\n{code}\n```\n"


@pytest.mark.parametrize(
    "text",
    [
        fence("sql", "SELECT title\nFROM books;"),
        fence("sql", "SELECT 1;\nSELECT title FROM books;  -- the titles\nSELECT 2;"),
        "Write `SELECT title FROM books`.\n",
        fence("python", 'rows = run("SELECT title FROM books")'),
    ],
)
def test_a_text_that_is_the_answer_is_found(tmp_path: Path, text: str) -> None:
    found = course_answers.shown_answers(lesson(tmp_path, text))
    assert found.warnings == ["one: exercise 1 (query) is answered by en.md: line 3"]
    assert (found.skipped, found.tried) == ([], 2)


def test_a_function_of_another_name_that_is_the_answer_is_found(tmp_path: Path) -> None:
    code = "import math\n\n\ndef add(values):\n    return int(math.fsum(values))\n\n\nprint(add(broken))"
    found = course_answers.shown_answers(lesson(tmp_path, fence("python", code)))
    assert found.warnings == ["one: exercise 2 (total) is answered by en.md: line 3"]


@pytest.mark.parametrize(
    "text",
    [
        fence("sql", "SELECT price FROM books;"),
        fence("python", "def add(values):\n    return 3"),
        fence("python", "def add(a, b):\n    return a + b"),
        fence("python", "def add(values):\n    return missing(values)"),
        fence("python", "def add(:"),
        "No code.\n",
    ],
)
def test_another_code_is_no_answer(tmp_path: Path, text: str) -> None:
    found = course_answers.shown_answers(lesson(tmp_path, text))
    assert (found.warnings, found.skipped) == ([], [])


def test_a_quiz_that_shows_the_answer_is_found(tmp_path: Path) -> None:
    found = course_answers.shown_answers(lesson(tmp_path, "Text.\n", **{"quiz.yaml": QUIZ}))
    assert found.warnings == ["one: exercise 1 (query) is answered by quiz.yaml: which"]


def test_a_solved_exercise_is_not_tried(tmp_path: Path) -> None:
    solved = EXERCISE.replace("raise NotImplementedError", 'return "SELECT title FROM books"', 1)
    text = fence("sql", "SELECT title FROM books")
    found = course_answers.shown_answers(lesson(tmp_path, text, **{"ex_sum_exercise.py": solved}))
    assert (found.warnings, found.tried) == ([], 1)


def test_a_code_that_never_ends_stops_the_block(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(course_answers, "SECONDS", 3)
    text = fence("python", "def add(values):\n    while True:\n        pass")
    found = course_answers.shown_answers(lesson(tmp_path, text))
    assert found.skipped == ["one: not tried: stopped after 3 s"]


def test_the_files_of_the_course_stay_as_they_are(tmp_path: Path) -> None:
    root = lesson(tmp_path, fence("sql", "SELECT title FROM books"))
    before = {path: path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}
    _ = course_answers.shown_answers(root)
    assert {path: path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()} == before


def test_the_command_warns_and_does_not_fail(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = lesson(tmp_path, fence("sql", "SELECT title FROM books"))
    assert course.main(["--root", str(root), "answers"]) == 0
    said = capsys.readouterr()
    assert said.out == "course answers: 2 exercises tried, 0 blocks not tried, 1 warnings\n"
    assert "warning: one: exercise 1 (query)" in said.err
