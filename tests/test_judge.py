"""The judge itself: a good test passes, a bad one is told what is wrong with it."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from judge import Right, Wrong, judge, written

if TYPE_CHECKING:
    from collections.abc import Callable


def double(number: int) -> int:
    return number * 2


twice = double


def add_two(number: int) -> int:
    return number + 2


def square(number: int) -> int:
    return number * number


WRONG = [Wrong("it adds two", add_two), Wrong("it squares", square)]


def good() -> None:
    assert double(5) == 10


def weak() -> None:
    # 2 + 2, 2 * 2: every program gives 4.
    assert double(2) == 4


def half_weak() -> None:
    # 0 * 2 and 0 * 0 agree, 0 + 2 does not.
    assert double(0) == 0


def mistaken() -> None:
    assert double(5) == 11


def idle() -> None:
    assert WRONG


def skipping() -> None:
    pytest.skip("later")


def unwritten() -> None:
    raise NotImplementedError


def expects_an_error() -> None:
    with pytest.raises(ValueError, match="number"):
        _ = double(5)


def by_another_name() -> None:
    assert twice(5) == 10


@pytest.mark.parametrize(("number", "right"), [(5, 10), (2, 4)])
def by_table(number: int, right: int) -> None:
    assert double(number) == right


@pytest.mark.parametrize("number", [pytest.param(5, id="five")])
@pytest.mark.parametrize("more", [0, 1])
def by_two_tables(number: int, more: int) -> None:
    assert double(number + more) == 10 + 2 * more


@pytest.mark.parametrize("number", [2, 0])
def by_weak_table(number: int) -> None:
    assert double(number) == number * number


@pytest.mark.parametrize("number", [])
def by_empty_table(number: int) -> None:
    assert double(number) == 10


@pytest.mark.skip
def marked_skip() -> None:
    assert double(5) == 10


@pytest.mark.xfail
def marked_xfail() -> None:
    assert double(5) == 10


class TestDouble:
    right: int = 0

    def setup_method(self) -> None:
        self.right = 10

    def test_in_a_class(self) -> None:
        assert double(5) == self.right


class Unseen:
    def test_pytest_skips_this_class(self) -> None:
        assert double(5) == 10


@pytest.mark.parametrize("test", [good, by_another_name, by_table, by_two_tables])
def test_a_good_test_is_accepted(test: Callable[..., None]) -> None:
    judge(test, double, WRONG)


def test_a_test_is_found_alone_and_in_a_class() -> None:
    here = sys.modules[__name__]
    assert written(here, "good") is good
    judge(written(here, "test_in_a_class"), double, WRONG)


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("test_pytest_skips_this_class", "must start with Test: Unseen"),
        ("test_gone", "no test_gone in your file"),
    ],
)
def test_a_test_that_is_not_there_is_named(name: str, message: str) -> None:
    with pytest.raises(AssertionError, match=message):
        _ = written(sys.modules[__name__], name)


@pytest.mark.parametrize(
    ("test", "message"),
    [
        (weak, r"wrong program: it adds two\. Caught: 0 of 2\.\n.*`assert`\?\nAlso missed: it squ"),
        (half_weak, r"wrong program: it squares\. Caught: 1 of 2\.$"),
        (mistaken, r"fails on a correct program: line \d+, assert double\(5\) == 11"),
        (idle, r"never calls the program \(double\)"),
        (skipping, "skips itself"),
        (marked_skip, "marked `skip`"),
        (marked_xfail, "marked `xfail`"),
        (by_empty_table, "table .* is empty"),
        (by_weak_table, r"wrong program: it squares\. Caught: 1 of 2\."),
        (expects_an_error, "fails on a correct program: Failed: DID NOT RAISE"),
    ],
)
def test_a_bad_test_is_told_why(test: Callable[..., None], message: str) -> None:
    with pytest.raises(AssertionError, match=message):
        judge(test, double, WRONG)


def test_a_test_that_asks_for_more_than_the_promise_is_told_so() -> None:
    def without_zero(number: int) -> int:
        return number * 2 if number else 1

    also_right = [Right("it promises nothing for 0", without_zero)]
    judge(good, double, WRONG, also_right=also_right)

    def wants_zero() -> None:
        assert double(0) == 0
        assert double(5) == 10

    told = r"right too: it promises nothing for 0\.\nIt fails at line \d+, assert"
    with pytest.raises(AssertionError, match=told):
        judge(wants_zero, double, WRONG, also_right=also_right)


def test_an_unwritten_test_stays_unwritten() -> None:
    with pytest.raises(NotImplementedError):
        judge(unwritten, double, WRONG)


def test_the_program_with_a_bug_is_replaced_too() -> None:
    def checks_add_two() -> None:
        assert add_two(5) == 10

    judge(checks_add_two, double, WRONG, replaces=add_two)


def test_the_real_program_is_back_after_the_judge() -> None:
    judge(good, double, WRONG)
    assert double(5) == 10


def save(path: Path, text: str) -> None:
    _ = path.write_text(text, encoding="utf-8")


def save_twice(path: Path, text: str) -> None:
    _ = path.write_text(text + text, encoding="utf-8")


def save_elsewhere(path: Path, text: str) -> None:
    _ = Path(path.name).write_text(text, encoding="utf-8")


def add(path: Path, text: str) -> None:
    with path.open("a", encoding="utf-8") as file:
        _ = file.write(text)


SAVES = [
    Wrong("it writes the text twice", save_twice),
    Wrong("it ignores the folder", save_elsewhere),
    Wrong("it adds to the old text", add),
]


def saves_in_tmp_path(tmp_path: Path) -> None:
    file = tmp_path / "a.txt"
    save(file, "old")
    save(file, "new")
    assert file.read_text(encoding="utf-8") == "new"


def saves_once(tmp_path: Path) -> None:
    save(tmp_path / "a.txt", "new")
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "new"


def saves_beside_the_program() -> None:
    save(Path("a.txt"), "new")
    assert Path("a.txt").read_text(encoding="utf-8") == "new"


def asks_for_more(tmp_path: Path, capsys: object) -> None:
    assert tmp_path
    assert capsys


def test_a_test_with_a_file_is_accepted(tmp_path: Path) -> None:
    before = Path.cwd()
    judge(saves_in_tmp_path, save, SAVES, tmp_path=tmp_path)
    assert Path.cwd() == before


@pytest.mark.parametrize(
    ("test", "wrong", "message"),
    [
        # The folder is new for each program, else the text of the last one would be found.
        (saves_once, SAVES, r"it adds to the old text\. Caught: 2 of 3\."),
        (saves_beside_the_program, SAVES[:1], r"leaves a file outside tmp_path: a\.txt"),
        (asks_for_more, SAVES, "asks for capsys; .* only the fixture tmp_path"),
    ],
)
def test_a_bad_test_with_a_file_is_told_why(
    tmp_path: Path,
    test: Callable[..., None],
    wrong: list[Wrong[[Path, str], None]],
    message: str,
) -> None:
    with pytest.raises(AssertionError, match=message):
        judge(test, save, wrong, tmp_path=tmp_path)


def show(text: str) -> None:
    print(text)


def show_twice(text: str) -> None:
    print(text)
    print(text)


def reads_the_screen(capsys: pytest.CaptureFixture[str]) -> None:
    show("tea")
    assert capsys.readouterr().out == "tea\n"


def test_a_test_may_read_the_screen(capsys: pytest.CaptureFixture[str]) -> None:
    print("from an earlier run")
    judge(reads_the_screen, show, [Wrong("it shows it twice", show_twice)], capsys=capsys)


def test_a_fixture_needs_the_consent_of_the_exercise() -> None:
    with pytest.raises(AssertionError, match=r"asks for tmp_path; .* no fixture"):
        judge(saves_in_tmp_path, save, SAVES)


def test_an_answer_changed_within_a_second_is_read_again(tmp_path: Path) -> None:
    """Same size, same time of saving: Python alone would run the bytecode of the first answer."""
    answer = tmp_path / "answer.py"
    save(tmp_path / "conftest.py", "import judge\n\njudge.read_sources_afresh()\n")
    save(tmp_path / "test_it.py", "import answer\n\ndef test_it():\n    assert answer.DAYS == 30\n")
    options = ["-q", "-c", os.devnull, "--rootdir", tmp_path, tmp_path]
    codes: list[int] = []
    for text in ("DAYS = 30\n", "DAYS = 20\n"):
        save(answer, text)
        os.utime(answer, (1_000_000_000, 1_000_000_000))
        done = subprocess.run(  # noqa: S603 - this Python and files of this test
            [sys.executable, "-m", "pytest", *options],
            env={**os.environ, "PYTHONPATH": str(Path(__file__).parents[1] / "template/tools")},
            capture_output=True,
            check=False,
        )
        codes.append(done.returncode)
    assert codes == [0, 1]
