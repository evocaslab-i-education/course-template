"""`check <exercise>`, `next` and `hint`: what a learner reads, and what is kept in the progress file."""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

import course
import course_fixes
import course_run
import course_serve
import course_slips
import course_tutor
import pytest
from test_course_links import block, manifest, write_course

STUB = '''def double(v: int) -> int:
    """Exercise 1. Twice the number."""
    raise NotImplementedError


def total(v: list[int]) -> int:
    """Exercise 2. Add up all of them."""
    raise NotImplementedError
'''
SOLVED_FIRST = STUB.replace('number."""\n    raise NotImplementedError', 'number."""\n    return v * 2')
TEST = """import pytest
from ex_numbers import double, total


@pytest.mark.xfail(raises=NotImplementedError)
def test_exercise_1_doubles() -> None:
    assert double(2) == 4


@pytest.mark.xfail(raises=NotImplementedError)
def test_exercise_2_adds() -> None:
    assert total([1, 2]) == 3
"""
HINTS = """## Exercise 1

### Start

Read the name of the function.

### Then

One operator is enough.

## Exercise 2

### Start

Go through the list.

### Then

Keep a running sum.
"""
SECRET = "return v * 2"


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "demo"
    write_course(folder, manifest("demo", block("one")))
    one = folder / "blocks" / "one"
    _ = (one / "ex_numbers.py").write_text(STUB, "utf-8")
    _ = (one / "test_ex_numbers_exercise.py").write_text(TEST, "utf-8")
    for lang in ("uk", "en"):
        _ = (one / f"hints.{lang}.md").write_text(HINTS, "utf-8")
    _ = (folder / "conftest.py").write_text(
        "import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).parent / 'blocks' / 'one'))\n",
        "utf-8",
    )
    monkeypatch.setattr(course_fixes, "PYTEST", [sys.executable, "-m", "pytest"])
    return folder


def run(root: Path, capsys: pytest.CaptureFixture[str], *arguments: str) -> tuple[int, str]:
    status = course.main(["--root", str(root), *arguments, "--lang", "en"])
    return status, capsys.readouterr().out


def events(root: Path) -> list[dict[str, Any]]:
    log = json.loads((root / "build" / "course-progress.json").read_text("utf-8"))
    assert log["format"] == "course-progress/2"
    return log["events"]


def results(root: Path) -> list[tuple[str, str]]:
    return [(event["q"], event["result"]) for event in events(root) if event["type"] == "exercise"]


def test_a_failed_check_names_file_and_line_and_gives_a_hint(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status, out = run(root, capsys, "check", "one/1")
    assert status == 1
    assert "\nblocks/one/ex_numbers.py:3: NotImplementedError" in out
    assert "Read the name of the function." in out
    assert "One operator is enough." not in out
    assert "exercise 2" not in out
    assert results(root) == [("demo/one#exercise-1", "wrong")]


def test_a_wrong_answer_names_the_test_line_and_the_function(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = (root / "blocks/one/ex_numbers.py").write_text(STUB.replace("raise NotImplementedError", "return 0", 1), "utf-8")
    status, out = run(root, capsys, "check", "one/1")
    assert status == 1
    assert "\nblocks/one/test_ex_numbers_exercise.py:7: assert 0 == 4" in out
    assert "\nblocks/one/ex_numbers.py:1: " in out
    assert SECRET not in out


def test_a_file_checks_its_exercises_and_the_result_is_kept_once(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = (root / "blocks/one/ex_numbers.py").write_text(SOLVED_FIRST, "utf-8")
    for _ in range(2):
        status, out = run(root, capsys, "check", "blocks/one/ex_numbers.py")
        assert status == 1
    assert "exercise 1 (double): passed" in out
    assert "exercise 2 (total): not passed" in out
    assert "Go through the list." in out
    assert results(root) == [("demo/one#exercise-1", "right"), ("demo/one#exercise-2", "wrong")]


def test_next_goes_to_the_first_exercise_not_passed(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    status, out = run(root, capsys, "next")
    assert status == 0
    assert "exercise 1 (double)" in out
    assert "blocks/one/ex_numbers.py:1" in out
    _ = (root / "blocks/one/ex_numbers.py").write_text(SOLVED_FIRST, "utf-8")
    assert run(root, capsys, "check", "one/1")[0] == 0
    assert "exercise 2 (total)" in run(root, capsys, "next")[1]


def test_hints_come_one_at_a_time(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    first = run(root, capsys, "hint", "one/1")[1]
    assert "Read the name" in first
    assert "One operator" not in first
    assert "One operator" in run(root, capsys, "hint", "one/1")[1]
    status, again = run(root, capsys, "hint", "one/1")
    assert status == 0
    assert "no more hints" in again
    assert "One more hint" not in run(root, capsys, "check", "one/1")[1]


def test_a_hint_with_all_passed_and_no_exercise_named_says_so(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    solved = SOLVED_FIRST.replace("raise NotImplementedError", "return sum(v)")
    _ = (root / "blocks/one/ex_numbers.py").write_text(solved, "utf-8")
    assert run(root, capsys, "check", "one")[0] == 0
    status, out = run(root, capsys, "hint")
    assert status == 0
    assert "All exercises are passed." in out


def test_a_hint_with_a_solution_is_not_shown(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    leak = HINTS.replace("Read the name of the function.", f"```python\ndef double(v):\n    {SECRET}\n```")
    _ = (root / "blocks/one/hints.en.md").write_text(leak, "utf-8")
    status, out = run(root, capsys, "check", "one/1")
    assert status == 1
    assert SECRET not in out


def test_the_saved_file_is_the_one_checked(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    other = root / "blocks/one/ex_other.py"
    _ = other.write_text('def one() -> int:\n    """Exercise 3. One."""\n    raise NotImplementedError\n', "utf-8")
    _ = (root / "blocks/one/test_ex_other_exercise.py").write_text(
        "from ex_other import one\n\n\ndef test_exercise_3_one() -> None:\n    assert one() == 1\n", "utf-8"
    )
    now = time.time()
    os.utime(root / "course.yaml", (now - 100, now - 100))
    os.utime(root / "blocks/one/ex_numbers.py", (now - 200, now - 200))
    out = run(root, capsys, "check", "--saved")[1]
    assert "exercise 3 (one)" in out
    assert "exercise 1" not in out


@pytest.mark.parametrize("ref", ["nothing", "one/9", "course.yaml", "../x.py"])
def test_what_is_no_exercise_is_said(root: Path, capsys: pytest.CaptureFixture[str], ref: str) -> None:
    with pytest.raises(SystemExit) as stop:
        _ = run(root, capsys, "check", ref)
    assert "no exercise" in str(stop.value)


def test_a_damaged_progress_file_is_left_alone(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (root / "build").mkdir()
    _ = (root / "build" / "course-progress.json").write_text("{", "utf-8")
    status, out = run(root, capsys, "check", "one/1")
    assert status == 1
    assert "not saved" in out
    assert (root / "build" / "course-progress.json").read_text("utf-8") == "{"


RUST_PANIC = """running 2 tests
test exercise_1_doubles ... FAILED
test exercise_2_adds ... ok

failures:

---- exercise_1_doubles stdout ----

thread 'exercise_1_doubles' (12) panicked at blocks/one/code/src/lib.rs:4:5:
not yet implemented
note: run with `RUST_BACKTRACE=1` environment variable to display a backtrace
"""
RUST_BROKEN = """   Compiling one v0.1.0
warning: unused variable
 --> blocks/one/code/src/lib.rs:2:1
error[E0308]: mismatched types
 --> blocks/one/code/src/lib.rs:4:5
  |
error: could not compile `one`
"""


def test_rust_output_gives_file_and_line(tmp_path: Path) -> None:
    passed, failed = course_run.outcomes(".rs", RUST_PANIC)
    assert passed == {2}
    assert failed == {1: course_run.Failure("blocks/one/code/src/lib.rs", 4, "not yet implemented")}
    assert course_run.broken(tmp_path, ".rs", RUST_BROKEN) == course_run.Failure(
        "blocks/one/code/src/lib.rs", 4, "error[E0308]: mismatched types"
    )


def test_a_passed_exercise_is_on_the_served_page(
    root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = (root / "blocks" / "one" / "ex_numbers.py").write_text(SOLVED_FIRST, "utf-8")
    assert run(root, capsys, "check", "one/1")[0] == 0
    tutor = course_tutor.Tutor(course_tutor.model_address("http://127.0.0.1:9/v1"), "", 1)
    server = course_serve.prepare_server(root, tmp_path / "served", 0, tutor)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        with urllib.request.urlopen(f"{base}/blocks/one/en.html") as answer:
            page = answer.read().decode()
        with urllib.request.urlopen(f"{base}{course_serve.RESULTS}") as answer:
            served = json.loads(answer.read())
    finally:
        server.shutdown()
        server.server_close()
    assert f'<meta name="course-results" content="{course_serve.RESULTS}">' in page
    assert 'data-block="demo/one"' in page
    # The list shows the exercise's own number, not its place in the list.
    assert '<li value="2" data-n="2" data-file="blocks/one/ex_numbers.py" data-line="6">' in page
    assert "../../course_results.js" in page
    assert served["root"] == root.resolve().as_posix()
    assert [(event["q"], event["result"]) for event in served["events"]] == [
        ("demo/one#exercise-1", "right")
    ]


SLIPS = {
    "comma": ("return v * 0,05", "0,05"),
    "unit": ("return 200 Wh", "Wh"),
    "quotes": ("return “two”", "“"),
    "times": ("return v x 2", "*"),
}
WORDS = {"en": "Python cannot read this line", "uk": "Python не може прочитати цей рядок"}


@pytest.mark.parametrize("lang", ["en", "uk"])
@pytest.mark.parametrize("slip", SLIPS)
def test_a_file_that_python_cannot_read_names_the_line_and_the_change(
    root: Path, capsys: pytest.CaptureFixture[str], slip: str, lang: str
) -> None:
    line, told = SLIPS[slip]
    _ = (root / "blocks/one/ex_numbers.py").write_text(STUB.replace("raise NotImplementedError", line, 1), "utf-8")
    say = course_run.words("run", lang)
    for ref in ("blocks/one/ex_numbers.py", "one", "one/1", "--saved"):
        status = course.main(["--root", str(root), "check", ref, "--lang", lang])
        out = capsys.readouterr().out
        assert status == 1, ref
        assert f"blocks/one/ex_numbers.py:3: {WORDS[lang]}: {line}" in out, out
        advice = say[f"slip_{slip}"].split("{")[0]
        assert advice in out, out
        assert told in out
        assert "no exercise there" not in out
        assert "немає вправи" not in out


@pytest.mark.parametrize("action", ["next", "hint"])
def test_next_and_hint_name_the_unreadable_line(
    root: Path, capsys: pytest.CaptureFixture[str], action: str
) -> None:
    _ = (root / "blocks/one/ex_numbers.py").write_text(STUB.replace("raise NotImplementedError", "return 2 x v", 1), "utf-8")
    status, out = run(root, capsys, action)
    assert status == 1
    assert "blocks/one/ex_numbers.py:3: Python cannot read this line" in out


@pytest.mark.parametrize(
    ("line", "kind"),
    [("x = 200Wh", "unit"), ("x = 12,5 Вт·год", "unit"), ("x = 3 × 4", "times"), ("x = 2x3", "times"), ("x = (1", "other")],
)
def test_the_slip_of_a_line(line: str, kind: str) -> None:
    found = course_slips.unreadable(line + "\n")
    assert found is not None
    assert kind in [one.kind for one in found.slips], found


def test_a_comma_that_python_reads_is_named_after_a_failed_test(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = (root / "blocks/one/ex_numbers.py").write_text(STUB.replace("raise NotImplementedError", "return 2,5", 1), "utf-8")
    status, out = run(root, capsys, "check", "one/1")
    assert status == 1
    assert "blocks/one/ex_numbers.py:3: Write a decimal number with a dot: 2.5, not 2,5." in out


def test_the_exercises_follow_the_blocks_of_every_path(tmp_path: Path) -> None:
    paths = "".join(
        f"\n  - {{id: {name}, title: {{uk: S, en: S}}, blocks: [{first}]}}"
        for name, first in (("start", "three"), ("more", "two"))
    )
    write_course(tmp_path, manifest("demo", block("one") + block("two") + block("three"), paths))
    for name in ("one", "two", "three"):
        _ = (tmp_path / "blocks" / name / "ex_numbers.py").write_text(STUB, "utf-8")
    order = dict.fromkeys(target.block["id"] for target in course_run.Work(tmp_path, "en").targets())
    assert list(order) == ["three", "two", "one"]


def test_the_reason_of_a_checker_without_frames_is_shown() -> None:
    body = "Failed: wrong sum\nWhy: the last number is missing\n---- Captured stdout call ----\nnoise"
    output = f"___ test_exercise_1_adds ___\n{body}\n"
    _, failed = course_run.outcomes(".py", output)
    assert failed[1].message == "Failed: wrong sum\nWhy: the last number is missing"
