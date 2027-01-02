"""The tests of an exercise refuse the recorded wrong answers and say why in every language."""

import shutil
import subprocess
import sys
from pathlib import Path

import course
import course_fixes
import course_mistakes
import course_run
import course_study
import pytest
from course_map import load_all
from test_course_links import block, manifest, write_course

ROOT = Path(__file__).parent.parent
TOOLS = ROOT / "template" / "tools"
CONFTEST = next((ROOT / "template").glob("*conftest.py*"))
STRICT = '[tool.pytest.ini_options]\naddopts = "--strict-markers"\npythonpath = ["tools"]\n'
EXERCISE = '''def total(numbers: list[int]) -> int:
    """Exercise 1. Return the sum."""
    raise NotImplementedError


class Shop:
    def page(self) -> str:
        """Exercise 2. Return the heading of the page."""
        raise NotImplementedError
'''
WHY = '@pytest.mark.why(uk="сума всіх чисел", en="the sum of all numbers")\n'
TESTS = f"""import pytest
from ex_sum_exercise import Shop, total


@pytest.mark.xfail(raises=NotImplementedError)
{WHY}def test_exercise_1_total() -> None:
    assert total([1, 2]) == 3


@pytest.mark.xfail(raises=NotImplementedError)
def test_exercise_2_page() -> None:
    assert Shop().page() == "<h1>Hi</h1>", "the page needs one heading\\nсторінці потрібен один заголовок"
"""
MISTAKES = """format: mistakes/1
exercises:
  1:
    only the first: |
      return numbers[0]
    a crash: |
      return numbers[9]
  2:
    no tag: |
      return "Hi"
    nothing: |
      return ""
"""


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Write a course with the template's own conftest.py and strict marks."""
    folder = tmp_path / "demo"
    write_course(folder, manifest("demo", block("one")))
    _ = shutil.copytree(TOOLS, folder / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    _ = shutil.copy(CONFTEST, folder / "conftest.py")
    _ = (folder / "pyproject.toml").write_text(STRICT, "utf-8")
    write(folder, "ex_sum_exercise.py", EXERCISE)
    write(folder, "test_ex_sum_exercise.py", TESTS)
    write(folder, "mistakes.yaml", MISTAKES)
    for module in (course_mistakes, course_fixes):
        monkeypatch.setattr(module, "PYTEST", [sys.executable, "-m", "pytest"])
    return folder


def write(root: Path, name: str, text: str) -> None:
    _ = (root / "blocks" / "one" / name).write_text(text, "utf-8")


def test_mistakes_refused_with_a_reason_give_no_warning(root: Path) -> None:
    assert course_mistakes.mistakes(root) == ([], 4)


def test_the_course_stays_as_it_is(root: Path) -> None:
    before = {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}
    _ = course_mistakes.mistakes(root)
    assert {path: path.read_bytes() for path in root.rglob("*") if path.is_file()} == before


def test_a_wrong_answer_that_passes_is_named(root: Path) -> None:
    write(root, "mistakes.yaml", MISTAKES.replace("numbers[0]", "3"))
    assert course_mistakes.mistakes(root).warnings == ["one: exercise 1: the wrong answer `only the first` passes"]


@pytest.mark.parametrize(
    ("old", "new", "missing"),
    [
        (WHY, "", "uk and en"),
        (', en="the sum of all numbers"', "", "en"),
        ('uk="сума всіх чисел", ', "", "uk"),
    ],
)
def test_a_reason_is_asked_in_each_language(root: Path, old: str, new: str, missing: str) -> None:
    write(root, "test_ex_sum_exercise.py", TESTS.replace(old, new))
    assert course_mistakes.mistakes(root).warnings == [
        f"one: exercise 1: `{name}` is refused without a reason in {missing}" for name in ("only the first", "a crash")
    ]


def test_what_a_test_prints_is_a_reason_too(root: Path) -> None:
    printed = "    print('усі числа треба додати')\n    print('add up all the numbers')\n    assert total"
    write(root, "test_ex_sum_exercise.py", TESTS.replace(WHY, "").replace("    assert total", printed))
    assert course_mistakes.mistakes(root).warnings == []


def test_languages_with_the_same_letters_need_the_mark() -> None:
    said = ["add up all the numbers"]
    assert course_mistakes.untold(said, ["en", "uk"]) == ["uk"]
    assert course_mistakes.untold(said, ["en", "de"]) == ["en", "de"]


def test_a_study_pack_does_not_hold_the_mistakes(root: Path) -> None:
    pack = course_study.pack_text(root, load_all(root), ("", "one"), "en")
    assert pack
    assert "ex_sum_exercise.py" in pack
    assert "only the first" not in pack


def test_fewer_than_two_mistakes_are_a_warning(root: Path) -> None:
    (root / "blocks" / "one" / "mistakes.yaml").unlink()
    found = course_mistakes.mistakes(root)
    assert found == (["one: exercise 1, 2: fewer than 2 wrong answers in mistakes.yaml"], 0)


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        ("mistakes/1", "mistakes/2", "one/mistakes.yaml: starts with `format: mistakes/1`"),
        ("exercises:", "exercises: [", "one/mistakes.yaml: cannot be read"),
        ("numbers[0]", "numbers[0", "`only the first` was not tried: is no Python"),
        ("  2:\n", "  7:\n", "exercise 7: `no tag` was not tried: has no exercise in the block"),
        ("numbers[0]", "1\nwhile True: pass", "one/mistakes.yaml: cannot be read"),
    ],
)
def test_what_cannot_be_tried_is_said(root: Path, old: str, new: str, said: str) -> None:
    write(root, "mistakes.yaml", MISTAKES.replace(old, new))
    assert any(said in warning for warning in course_mistakes.mistakes(root).warnings)


def test_an_answer_that_never_ends_is_said(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(course_mistakes, "SECONDS", 3)
    write(root, "mistakes.yaml", MISTAKES.replace('return ""', "while True: pass"))
    warnings = course_mistakes.mistakes(root).warnings
    assert warnings == ["one: exercise 2: `nothing` was not tried: stopped after 3 s"]


def test_a_right_answer_in_another_style_has_to_pass(root: Path, tmp_path: Path) -> None:
    file = tmp_path / "right.yaml"
    _ = file.write_text("one:\n  1:\n    sum: return sum(numbers)\n    wrong: return 0\n", "utf-8")
    found = course_mistakes.right_answers(root, file)
    assert found == (["one: exercise 1: the right answer `wrong` is refused"], 2)


def test_right_answers_do_not_stand_in_a_block(root: Path) -> None:
    with pytest.raises(SystemExit, match="does not belong"):
        _ = course_mistakes.right_answers(root, root / "blocks" / "one" / "mistakes.yaml")


def test_the_command_warns_and_does_not_fail(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(root, "mistakes.yaml", MISTAKES.replace("numbers[0]", "3"))
    assert course.main(["--root", str(root), "mistakes"]) == 0
    said = capsys.readouterr()
    assert said.out == "course mistakes: 4 answers tried, 1 warnings\n"
    assert said.err.startswith("warning: one: exercise 1")


def test_a_copied_block_keeps_its_reasons(root: Path) -> None:
    """Strict marks, the block alone in a new course: the reason stands under the error."""
    write(root, "ex_sum_exercise.py", EXERCISE.replace("raise NotImplementedError", "return 0", 1))
    command = [sys.executable, "-m", "pytest", "--runxfail", "-q", "blocks/one"]
    done = subprocess.run(command, cwd=root, check=False, capture_output=True, text=True, encoding="utf-8")
    assert "E       Чому: сума всіх чисел" in done.stdout, done.stdout + done.stderr
    assert "E       Why: the sum of all numbers" in done.stdout


def test_the_reason_of_a_test_with_spaces_in_its_name_is_not_mixed_up() -> None:
    frame = "blocks/one/test_one.py:{}: in test\nE   AssertionError: no\nE   Why: rule {}\n"
    output = f"____ test_exercise_1_a ____\n{frame.format(3, 1)}____ test_exercise_2_b[7 pages-9] ____\n{frame.format(9, 2)}"
    _, failed = course_run.outcomes(".py", output, "Why")
    assert {number: (one.line, one.why) for number, one in failed.items()} == {
        1: (3, "Why: rule 1"),
        2: (9, "Why: rule 2"),
    }


@pytest.mark.parametrize(("lang", "reason"), [("uk", "Чому: сума всіх чисел"), ("en", "Why: the sum of all numbers")])
def test_a_learner_reads_the_reason_in_the_own_language(root: Path, lang: str, reason: str) -> None:
    write(root, "ex_sum_exercise.py", EXERCISE.replace("raise NotImplementedError", "return 0", 1))
    work = course_run.Work(root, lang)
    _, lines = work.check(work.chosen("one/1"))
    assert reason in lines
    assert sum(line.startswith(("Чому:", "Why:")) for line in lines) == 1
