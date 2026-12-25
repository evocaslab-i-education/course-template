"""An exercise to fix is refused unless one of its tests fails."""

import sys
from pathlib import Path

import course_exercises
import course_fixes
import pytest

PY_WRONG = '''def total(v):
    """Exercise 1 (fix). Add up all of them."""
    return sum(v[1:])
'''
PY_TEST = '''import pytest
from ex_total_exercise import total


@pytest.mark.xfail(raises=AssertionError)
def test_exercise_1_adds_all():
    assert total([1, 2]) == 3
'''
RS_WRONG = "/// Exercise 1 (fix). Add up all of them.\npub fn total(v: &[i64]) -> i64 {\n    v[0]\n}\n"


def course(root: Path, files: dict[str, str]) -> Path:
    """Write a course of one block."""
    (root / "blocks" / "one").mkdir(parents=True)
    for name, text in files.items():
        file = root / "blocks" / "one" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        _ = file.write_text(text, encoding="utf-8")
    return root


@pytest.fixture(autouse=True)
def one_block(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(course_fixes, "load", lambda _: {"blocks": [{"id": "one"}]})
    monkeypatch.setattr(course_fixes, "PYTEST", [sys.executable, "-m", "pytest"])


@pytest.mark.parametrize("code", [PY_WRONG, RS_WRONG])
def test_an_exercise_to_fix_is_a_form(code: str) -> None:
    own = "t.rs" if "fn " in code else "t.py"
    files = {own: code.encode(), "tests/exercises.rs": b"fn exercise_1() {}\n"}
    assert course_exercises.marking_problems(files) == []
    assert course_exercises.solution_problems(files) == []


def test_a_wrong_exercise_passes_and_a_solved_one_is_refused(tmp_path: Path) -> None:
    root = course(tmp_path, {"ex_total_exercise.py": PY_WRONG, "test_ex_total_exercise.py": PY_TEST})
    assert course_fixes.fix_problems(root) == ([], 1)
    _ = (root / "blocks/one/ex_total_exercise.py").write_text(PY_WRONG.replace("v[1:]", "v"), encoding="utf-8")
    problems, _ = course_fixes.fix_problems(root)
    assert problems[0].startswith("one: exercise 1 (fix): none of its tests fails")


@pytest.mark.parametrize(
    ("line", "refused"),
    [
        ("test exercise_1_adds_all ... FAILED", False),
        ("test tests::exercise_1 - should panic ... FAILED", False),
        ("test exercise_10_other ... FAILED", True),
        ("test exercise_1_adds_all ... ok", True),
        ("error: could not compile `one`", True),
    ],
)
def test_a_rust_exercise_needs_a_failed_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, line: str, refused: bool
) -> None:
    monkeypatch.setattr(course_fixes, "CARGO", [sys.executable, "-c", f"print({line!r})"])
    root = course(tmp_path, {"code/Cargo.toml": "", "code/src/lib.rs": RS_WRONG})
    assert bool(course_fixes.fix_problems(root)[0]) is refused
