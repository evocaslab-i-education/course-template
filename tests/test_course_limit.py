"""The time limit of `check`: programs that do not end, wait, print without end, or are stopped."""

from __future__ import annotations

import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import course
import course_check
import course_fixes
import course_limit
import course_map
import pytest
from test_course_links import block, manifest, write_course

if TYPE_CHECKING:
    from collections.abc import Callable

CODE = '''def double(v: int) -> int:
    """Exercise 1. Twice the number."""
BODY


def total(v: list[int]) -> int:
    """Exercise 2. Add up all of them."""
    return sum(v)
'''
TEST = """from ex_numbers import double, total


def test_exercise_1_doubles() -> None:
    assert double(2) == 4


def test_exercise_1_doubles_again() -> None:
    assert double(3) == 6


def test_exercise_2_adds() -> None:
    assert total([1, 2]) == 3
"""


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "demo"
    write_course(folder, manifest("demo", block("one")))
    _ = (folder / "blocks/one/test_ex_numbers_exercise.py").write_text(TEST, "utf-8")
    _ = (folder / "conftest.py").write_text(
        "import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).parent / 'blocks' / 'one'))\n",
        "utf-8",
    )
    monkeypatch.setattr(course_fixes, "PYTEST", [sys.executable, "-m", "pytest"])
    monkeypatch.setattr(course_limit, "SECONDS", 1)
    # `run` reads the name it imported.
    monkeypatch.setattr("course_run.SECONDS", 1)
    return folder


def check(
    root: Path, capsys: pytest.CaptureFixture[str], body: str, ref: str = "one"
) -> tuple[int, str]:
    lines = "\n".join(f"    {line}" for line in body.splitlines())
    _ = (root / "blocks/one/ex_numbers.py").write_text(CODE.replace("BODY", lines), "utf-8")
    status = course.main(["--root", str(root), "check", ref, "--lang", "en"])
    return status, capsys.readouterr().out


def results(root: Path) -> dict[str, str]:
    events = json.loads((root / "build/course-progress.json").read_text("utf-8"))["events"]
    return {e["q"].rpartition("#")[2]: e["result"] for e in events if e["type"] == "exercise"}


@pytest.mark.parametrize(
    "body",
    [
        "while v:\n    v = v or 1\nreturn v",
        # `except Exception` does not keep the program running.
        "while True:\n    try:\n        v += 1\n    except Exception:\n        pass",
    ],
)
def test_a_loop_without_an_end_is_stopped_at_its_line(
    root: Path, capsys: pytest.CaptureFixture[str], body: str
) -> None:
    status, out = check(root, capsys, body)
    assert status == 1
    assert "it was still running after 1 s. Most often a loop never ends" in out
    assert "blocks/one/ex_numbers.py:" in out
    assert "Traceback" not in out
    # The other exercise still has its result.
    assert "exercise 2 (total): passed" in out
    assert results(root) == {"exercise-1": "wrong", "exercise-2": "right"}


def test_the_other_tests_of_a_stopped_exercise_do_not_wait_again(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    started = time.monotonic()
    _ = check(root, capsys, "while True:\n    pass", "one/1")
    both = time.monotonic() - started
    assert both < 1 + course_limit_grace()


def course_limit_grace() -> float:
    # The start of pytest on a busy machine; two waits of 1 s would still pass 2 s.
    return 8.0


def test_a_wait_that_cannot_be_interrupted_ends_the_run_and_keeps_no_other_result(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status, out = check(root, capsys, "import time\ntime.sleep(60)\nreturn v")
    assert status == 1
    assert "blocks/one/ex_numbers.py:4: The check stopped your program" in out
    assert "not checked: the check was stopped at exercise one/1" in out
    assert results(root) == {"exercise-1": "wrong"}


def test_waiting_for_typing_is_said_in_words(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = check(root, capsys, "return int(input()) * 2", "one/1")[1]
    assert "blocks/one/ex_numbers.py:3: Your program waits for typing (input())" in out


def test_endless_printing_is_stopped(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = check(root, capsys, "while True:\n    print('again' * 100)", "one/1")[1]
    assert "printed more than 1000000 characters" in out
    assert "againagain" not in out
    assert len(out) < 2000


def test_a_loop_outside_of_the_functions_is_stopped_too(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = check(root, capsys, "return v * 2\nwhile True:\n    pass", "one/1")[1]
    assert "still running" not in out
    code = CODE.replace("BODY", "    return v * 2\nwhile True:\n    pass")
    _ = (root / "blocks/one/ex_numbers.py").write_text(code, "utf-8")
    assert course.main(["--root", str(root), "check", "one/1", "--lang", "uk"]) == 1
    out = capsys.readouterr().out
    assert "Перевірка зупинила вашу програму: за 1 с" in out
    assert "blocks/one/ex_numbers.py:" in out


def test_a_block_may_ask_for_a_longer_limit(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_course(root, manifest("demo", block("one", more=", check_seconds: 30")))
    assert course_map.load(root)["blocks"][0].get("check_seconds") == 30
    out = check(root, capsys, "import time\ntime.sleep(1.5)\nreturn v * 2", "one/1")[1]
    assert "passed" in out


@pytest.mark.parametrize(("seconds", "bad"), [(1, False), (600, False), (0, True), ("9", True)])
def test_the_key_of_a_longer_limit_is_checked(seconds: object, *, bad: bool) -> None:
    entry: Any = {"check_seconds": seconds}
    assert bool(course_check.limit_problems(entry, "one")) is bad


def test_ctrl_c_is_answered_calmly_and_keeps_nothing(
    root: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupted(_process: subprocess.Popen[bytes], _seconds: float) -> bool:
        raise KeyboardInterrupt

    monkeypatch.setattr(course_fixes, "waited", interrupted)
    status, out = check(root, capsys, "return v * 2")
    assert status == 130
    assert out.strip().startswith("You stopped the check. Nothing is broken")
    assert not (root / "build/course-progress.json").exists()


def test_what_the_tests_started_is_ended_with_them(tmp_path: Path) -> None:
    mark = tmp_path / "still-here"
    child = f"import pathlib, time; time.sleep(3); pathlib.Path({str(mark)!r}).write_text('x')"
    parent = (
        "import subprocess, sys, time; "
        f"subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(60)"
    )
    output = course_fixes.run(tmp_path, [sys.executable, "-c", parent], seconds=1)
    assert output == "the tests ran longer than 1 s"
    time.sleep(3)
    assert not mark.exists()


@pytest.mark.skipif(sys.platform == "win32", reason="there is no SIGKILL there")
def test_a_group_of_its_own_is_asked_for_on_linux_and_macos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    killed: list[tuple[int, int]] = []
    monkeypatch.setattr(course_fixes.os, "killpg", lambda *given: killed.append(given))
    with (tmp_path / "out").open("wb") as output:
        process = course_fixes.start([sys.executable, "-c", ""], tmp_path, {}, output)
        course_fixes.stop(process)
    assert killed == [(process.pid, signal.SIGKILL)]


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def until(done: Callable[[], bool], seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if done():
            return True
        time.sleep(0.05)
    return False


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such signals")
@pytest.mark.parametrize("name", ["SIGKILL", "SIGTERM", "SIGHUP"])
def test_an_endless_program_ends_when_the_check_is_killed_or_its_terminal_closes(
    tmp_path: Path, name: str
) -> None:
    pids = tmp_path / "pid"
    loop = f"import os, pathlib\npathlib.Path({str(pids)!r}).write_text(str(os.getpid()))\nwhile True: pass"
    # As `uv` starts pytest: the endless program is not the direct child of the tool.
    middle = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {loop!r}])"
    tools = str(Path(course_fixes.__file__).parent)
    tool = (
        f"import sys, pathlib; sys.path.insert(0, {tools!r}); import course_fixes; "
        f"course_fixes.run(pathlib.Path({str(tmp_path)!r}), [sys.executable, '-c', {middle!r}], seconds=60)"
    )
    # A terminal that closes sends SIGHUP to the whole group of the tool.
    process = subprocess.Popen([sys.executable, "-c", tool], start_new_session=True)
    try:
        assert until(lambda: pids.exists() and bool(pids.read_text()), 30)
        os.killpg(process.pid, getattr(signal, name))
        _ = process.wait(10)
        assert until(lambda: not alive(int(pids.read_text())), 10)
    finally:
        process.kill()
        if pids.exists() and alive(int(pids.read_text())):
            os.kill(int(pids.read_text()), signal.SIGKILL)


def test_on_windows_the_tree_of_the_one_process_is_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[dict[str, Any]] = []
    ran: list[list[str]] = []
    fake = SimpleNamespace(pid=42, poll=lambda: None, wait=lambda: 0)
    monkeypatch.setattr(course_fixes.sys, "platform", "win32")
    monkeypatch.setattr(course_fixes.subprocess, "CREATE_NEW_PROCESS_GROUP", 512, raising=False)
    monkeypatch.setattr(
        course_fixes.subprocess, "Popen", lambda _, **options: (started.append(options), fake)[1]
    )
    monkeypatch.setattr(
        course_fixes.subprocess, "run", lambda arguments, **_: ran.append(arguments)
    )
    with (tmp_path / "out").open("wb") as output:
        process = course_fixes.start(["x"], tmp_path, {}, output)
        # No watcher there: a closed console ends its processes itself.
        with course_fixes.tied(process, "mark"):
            course_fixes.stop(process)
    assert started[0]["creationflags"] == 512
    assert started[0]["start_new_session"] is False
    assert ran == [["taskkill", "/T", "/F", "/PID", "42"]]


def test_a_rust_run_is_built_first_and_then_has_the_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[list[str], float | None]] = []

    def cargo(_root: Path, arguments: list[str], seconds: float | None = None) -> str:
        calls.append((arguments, seconds))
        return f"the tests ran longer than {seconds:g} s" if seconds else ""

    monkeypatch.setattr(course_limit, "run", cargo)
    arguments = ["cargo", "test", "--no-fail-fast", "--", "exercise_"]
    stopped = course_limit.run_limited(tmp_path, ".rs", arguments, 5)[1]
    assert calls == [(["cargo", "test", "--no-run"], None), (arguments, 5)]
    assert stopped == course_limit.Stopped(0, "", 0, 5)


def holding(token: str) -> list[int]:
    """Return the processes of this machine that hold `token` in their arguments."""
    found: list[int] = []
    for entry in Path("/proc").glob("[0-9]*"):
        with suppress(OSError):
            if token.encode() in (entry / "cmdline").read_bytes():
                found.append(int(entry.name))
    return found


BWRAP = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--unshare-pid", "--proc", "/proc"]


def can_sandbox() -> bool:
    if not shutil.which("bwrap"):
        return False
    return subprocess.run([*BWRAP, "true"], capture_output=True, check=False).returncode == 0


@pytest.mark.skipif(not Path("/proc/self/environ").exists(), reason="Linux only")
@pytest.mark.parametrize("kind", ["a session of its own", "bubblewrap"])
@pytest.mark.parametrize("ending", ["time is up", "the tests end", "the tool is killed"])
def test_nothing_of_a_sandbox_or_a_new_session_stays(
    tmp_path: Path, kind: str, ending: str
) -> None:
    if kind == "bubblewrap" and not can_sandbox():
        pytest.skip("bubblewrap cannot make a sandbox here")
    token = f"stays-{secrets.token_hex(8)}"
    endless = ["sh", "-c", "while :; do sleep 1; done", token]
    # A cleared environment and a new session: the hardest a course can ask of `bwrap`.
    wrapped = [*BWRAP, "--clearenv", "--setenv", "PATH", "/usr/bin:/bin", "--new-session"]
    inner = [*wrapped, *endless] if kind == "bubblewrap" else endless
    rest = "" if ending == "the tests end" else "time.sleep(60)"
    program = (
        "import subprocess, time; "
        f"subprocess.Popen({inner!r}, start_new_session=True); time.sleep(1); {rest}"
    )
    tools = str(Path(course_fixes.__file__).parent)
    seconds = 3 if ending == "time is up" else 60
    tool = (
        f"import sys, pathlib; sys.path.insert(0, {tools!r}); import course_fixes; "
        f"course_fixes.run(pathlib.Path({str(tmp_path)!r}), [sys.executable, '-c', {program!r}], "
        f"seconds={seconds})"
    )
    process = subprocess.Popen([sys.executable, "-c", tool], start_new_session=True)
    try:
        if ending == "the tool is killed":
            assert until(lambda: bool(holding(token)), 30)
            time.sleep(1.5)
            os.killpg(process.pid, signal.SIGKILL)
        _ = process.wait(30)
        assert until(lambda: not holding(token), 10)
    finally:
        process.kill()
        for pid in holding(token):
            with suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)


@pytest.mark.parametrize(("lang", "why"), [("en", "Why: twice"), ("uk", "Чому: удвічі")])
def test_a_refusal_without_a_traceback_keeps_its_words_and_its_reason(
    root: Path, capsys: pytest.CaptureFixture[str], lang: str, why: str
) -> None:
    tools = str(Path(course_fixes.__file__).parent)
    conftest = (root / "conftest.py").read_text("utf-8")
    _ = (root / "conftest.py").write_text(
        f"{conftest}sys.path.insert(0, {tools!r})\npytest_plugins = ['course_why']\n", "utf-8"
    )
    test = (
        "import pytest\n\n\n@pytest.mark.why(uk='удвічі', en='twice')\n"
        "def test_exercise_1_doubles() -> None:\n"
        "    pytest.fail('UA: замало. EN: too little.', pytrace=False)\n"
    )
    _ = (root / "blocks/one/test_ex_numbers_exercise.py").write_text(test, "utf-8")
    _ = (root / "blocks/one/ex_numbers.py").write_text(CODE.replace("BODY", "    return v"), "utf-8")
    assert course.main(["--root", str(root), "check", "one/1", "--lang", lang]) == 1
    out = capsys.readouterr().out
    assert ("\ntoo little.\n" if lang == "en" else "\nзамало.\n") in out
    assert f"\n{why}\n" in out
    assert "the test failed" not in out
