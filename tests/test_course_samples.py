"""A sample of a lesson that shows its output is run, and must print what the text shows."""

import sys
import time
from pathlib import Path

import course
import course_samples
import pytest

SHOP = 'print("paid 3")\nprint("failed 1")\n'


def command(output: str, info: str = "text", line: str = "uv run python blocks/one/ex_shop.py") -> str:
    """Return a lesson that runs a file and shows its output."""
    return f"# One\n\n```bash\n{line}\n```\n\n```{info}\n{output}```\n"


def program(code: str, output: str, info: str = "text") -> str:
    """Return a lesson with a whole program and its output."""
    return f"# One\n\n```python\n{code}```\n\n```{info}\n{output}```\n"


def lesson(root: Path, text: str, shop: str = SHOP, **languages: str) -> Path:
    """Write a course of one block."""
    block = root / "blocks" / "one"
    block.mkdir(parents=True)
    _ = (block / "ex_shop.py").write_text(shop, encoding="utf-8")
    for lang, words in {"en": text, **languages}.items():
        _ = (block / f"{lang}.md").write_text(words, encoding="utf-8")
    return root


@pytest.fixture(autouse=True)
def this_python(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        course_samples, "load", lambda _: {"languages": ["en", "uk"], "blocks": [{"id": "one"}]}
    )
    monkeypatch.setattr(course_samples, "PYTHON", [sys.executable])


def test_a_true_output_passes(tmp_path: Path) -> None:
    found = course_samples.run_samples(lesson(tmp_path, command("paid 3\nfailed 1\n")))
    assert (found.problems, found.skipped, found.ran) == ([], [], 1)


def test_a_wrong_output_names_the_line_and_shows_both(tmp_path: Path) -> None:
    [problem] = course_samples.run_samples(lesson(tmp_path, command("paid 3\nfailed 2\n"))).problems
    assert problem.startswith("one/en.md: line 7: ")
    assert "-failed 2" in problem
    assert "+failed 1" in problem


def test_each_language_is_compared(tmp_path: Path) -> None:
    root = lesson(tmp_path, command("paid 3\nfailed 1\n"), uk=command("paid 4\nfailed 1\n"))
    found = course_samples.run_samples(root)
    assert found.ran == 2
    assert [problem.split(":")[0] for problem in found.problems] == ["one/uk.md"]


def test_the_same_command_in_two_languages_runs_once(tmp_path: Path) -> None:
    text = command("run\n")
    shop = 'with open("log.txt", "a") as log:\n    _ = log.write("x")\nprint("run")\n'
    root = lesson(tmp_path, text, shop, uk=text)
    assert course_samples.run_samples(root).problems == []
    assert (root / "log.txt").read_text(encoding="utf-8") == "x"


def test_prose_may_stand_between_a_command_and_its_output_but_a_heading_may_not(tmp_path: Path) -> None:
    text = command("wrong\n")
    between = text.replace("\n\n```text", "\n\nIt prints:\n\n```text")
    assert len(course_samples.run_samples(lesson(tmp_path / "a", between)).problems) == 1
    apart = text.replace("\n\n```text", "\n\n## Next\n\n```text")
    assert course_samples.run_samples(lesson(tmp_path / "b", apart)).ran == 0


def test_a_program_in_the_text_runs_alone(tmp_path: Path) -> None:
    root = lesson(tmp_path, program("print(1 + 1)\n", "2\n"), uk=program("print(1 + 1)\n", "3\n"))
    found = course_samples.run_samples(root)
    assert [problem.split(":")[0] for problem in found.problems] == ["one/uk.md"]


def test_a_traceback_is_compared_without_the_folder(tmp_path: Path) -> None:
    shown = 'Traceback (most recent call last):\n  File "program.py", line 1, in <module>\n    1 / 0\n    ~~^~~\n'
    text = program("1 / 0\n", shown + "ZeroDivisionError: division by zero\n")
    assert course_samples.run_samples(lesson(tmp_path, text)).problems == []


def test_output_and_errors_keep_their_order(tmp_path: Path) -> None:
    shop = 'import sys\nprint("one")\nprint("two", file=sys.stderr)\nprint("three")\n'
    root = lesson(tmp_path, command("one\ntwo\nthree\n"), shop)
    assert course_samples.run_samples(root).problems == []


@pytest.mark.parametrize("dots", ["...", "…"])
def test_a_line_of_dots_stands_for_any_lines(tmp_path: Path, dots: str) -> None:
    shop = "for n in range(9):\n    print(n)\n"
    root = lesson(tmp_path / "a", command(f"0\n{dots}\n8\n"), shop)
    assert course_samples.run_samples(root).problems == []
    root = lesson(tmp_path / "b", command(f"0\n{dots}\n7\n"), shop)
    assert len(course_samples.run_samples(root).problems) == 1


def test_a_sample_with_a_reason_does_not_run(tmp_path: Path) -> None:
    text = command("id 7f3a\n", "text not-run: the id is random")
    found = course_samples.run_samples(lesson(tmp_path, text, 'open("ran", "w")\n'))
    assert (found.problems, found.ran) == ([], 0)
    assert found.skipped == ["one/en.md: line 7: not run: the id is random"]
    assert not (tmp_path / "ran").exists()


def test_a_reason_is_not_empty(tmp_path: Path) -> None:
    [problem] = course_samples.run_samples(lesson(tmp_path, command("x\n", "text not-run:"))).problems
    assert "say why" in problem


@pytest.mark.parametrize(
    "line",
    [
        "git reflog",
        "uv run python blocks/one/ex_shop.py | head -1",
        "uv run python blocks/one/ex_shop.py > out.txt",
        "uv run python blocks/one/ex_shop.py\nrm out.txt",
        'uv run python "blocks',
    ],
)
def test_a_command_the_tool_does_not_run_needs_a_reason(tmp_path: Path, line: str) -> None:
    found = course_samples.run_samples(lesson(tmp_path, command("x\n", line=line)))
    assert found.ran == 0
    assert "text not-run: <why>" in found.problems[0]


def test_cargo_run_without_a_package_is_the_learners_own_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(course_samples, "CARGO", [sys.executable, "-c", "print('used 140')"])
    text = command("used 140\n", line="cargo run -- -p")
    assert "own project" in course_samples.run_samples(lesson(tmp_path / "a", text)).skipped[0]
    text = command("used 140\n", line="cargo run -p one -- data.txt")
    found = course_samples.run_samples(lesson(tmp_path / "b", text))
    assert (found.problems, found.ran) == ([], 1)


def test_a_sample_that_hangs_is_stopped_with_its_children(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(course_samples, "SECONDS", 2)
    child = "import time; time.sleep(5); open('late', 'w')"
    shop = f'import subprocess, sys\nsubprocess.run([sys.executable, "-c", {child!r}])\n'
    start = time.monotonic()
    [problem] = course_samples.run_samples(lesson(tmp_path, command("x\n"), shop)).problems
    assert time.monotonic() - start < 4
    assert "stopped after 2 s" in problem
    time.sleep(max(0, start + 6 - time.monotonic()))
    assert not (tmp_path / "late").exists()


def test_a_sample_that_prints_without_end_is_stopped(tmp_path: Path) -> None:
    root = lesson(tmp_path, command("x\n"), "while True:\n    print('x' * 1000)\n")
    [problem] = course_samples.run_samples(root).problems
    assert "stopped" in problem
    assert len(problem) < 5000


def test_a_sample_has_no_network_but_this_computer(tmp_path: Path) -> None:
    # 192.0.2.1 is an address for documentation: nothing answers there.
    shop = (
        "import socket\n"
        "for host in ('192.0.2.1', 'example.org'):\n"
        "    try:\n"
        "        socket.create_connection((host, 80), timeout=1)\n"
        "    except OSError as error:\n"
        "        print(error)\n"
        "server = socket.create_server(('127.0.0.1', 0))\n"
        "socket.create_connection(server.getsockname()).close()\n"
        "print('here')\n"
    )
    root = lesson(tmp_path, command("a sample has no network\n" * 2 + "here\n"), shop)
    assert course_samples.run_samples(root).problems == []


def test_a_sample_reads_no_keyboard(tmp_path: Path) -> None:
    root = lesson(tmp_path, command("...\nEOFError: EOF when reading a line\n"), "input()\n")
    assert course_samples.run_samples(root).problems == []


def test_the_command_reports_and_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = lesson(
        tmp_path, command("paid 3\n"), uk=command("x\n", "text not-run: the id is random")
    )
    assert course.main(["--root", str(root), "samples"]) == 1
    said = capsys.readouterr()
    assert said.out == "course samples: 1 run, 1 not run, 1 errors\n"
    assert "one/uk.md: line 7: not run: the id is random" in said.err
