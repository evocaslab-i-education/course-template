"""`course mcp`: a scripted client over stdio, and what the tools refuse."""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

TOOLS = Path(__file__).parent.parent / "template" / "tools"
sys.path.insert(0, str(TOOLS))

import course_mcp_tools
from test_course_kinds import ALL
from test_course_links import block, manifest, write_course
from test_course_quiz import make

MODERN = "2026-07-28"
META = {
    "io.modelcontextprotocol/protocolVersion": MODERN,
    "io.modelcontextprotocol/clientCapabilities": {},
}
HINTS = "## Exercise 1\n\n### First\n\nLook at the owner.\n\n### Second\n\nSecond secret hint.\n"
# What a learner must not see before a try.
SECRETS = (
    "The value is moved.",
    "Each call ends the line.",
    "a <b>\\n  c",
    "`a` was moved.",
    "It skips the loop.",
    "Declare, test, change.",
    "frees once",
    "freed once",
    "one owner",
    "correct",
    "Two lines, not one.",
)
TRIES = {
    "string-move": {"picks": ["prints"]},
    "what-prints": {"text": "a <b> c"},
    "bad-line": {"picks": ["1"]},
    "put-in-order": {"picks": ["}", "let mut n = 0;"]},
    "say-why": {"text": "secret words of mine"},
}


@pytest.fixture
def root(tmp_path: Path) -> Path:
    course = make(tmp_path, ALL)
    for lang in ("uk", "en"):
        _ = (course / "blocks" / "one" / f"hints.{lang}.md").write_text(HINTS, "utf-8")
    return course


def session(root: Path, lines: list[object]) -> list[dict[str, Any]]:
    """Send lines to `course.py mcp` and return what it wrote, every line of it a message."""
    sent = b"".join(
        (line if isinstance(line, bytes) else json.dumps(line).encode()) + b"\n" for line in lines
    )
    done = subprocess.run(
        [sys.executable, str(TOOLS / "course.py"), "--root", str(root), "mcp"],
        input=sent,
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr.decode()
    replies = [json.loads(line) for line in done.stdout.decode().splitlines()]
    assert all(reply["jsonrpc"] == "2.0" for reply in replies)
    return replies


def request(number: int, method: str, **params: object) -> dict[str, object]:
    return {"jsonrpc": "2.0", "id": number, "method": method, "params": params | {"_meta": META}}


def call(number: int, name: str, **arguments: object) -> dict[str, object]:
    return request(number, "tools/call", name=name, arguments=arguments)


def text_of(reply: dict[str, Any]) -> str:
    return "\n".join(part["text"] for part in reply["result"]["content"])


def one(root: Path, name: str, **arguments: object) -> tuple[bool, str]:
    [reply] = session(root, [call(1, name, **arguments)])
    return reply["result"]["isError"], text_of(reply)


def events(root: Path) -> list[dict[str, Any]]:
    file = root / "build" / "course-progress.json"
    return json.loads(file.read_text("utf-8"))["events"] if file.exists() else []


def test_a_client_with_the_handshake_lists_and_calls(root: Path) -> None:
    opening = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}},
    }
    first, listed, called, ping = session(
        root,
        [
            opening,
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_blocks"}},
            {"jsonrpc": "2.0", "id": 4, "method": "ping"},
        ],
    )
    assert first["result"]["protocolVersion"] == "2025-06-18"
    assert "tools" in first["result"]["capabilities"]
    assert [tool["name"] for tool in listed["result"]["tools"]] == [
        "list_blocks",
        "read_block",
        "next_hint",
        "list_questions",
        "get_question",
        "submit_answer",
    ]
    assert "one" in text_of(called)
    assert ping["result"] == {}


def test_a_client_without_one_discovers_lists_and_calls(root: Path) -> None:
    found, listed, old, bare, missing = session(
        root,
        [
            request(1, "server/discover"),
            request(2, "tools/list"),
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/list",
                "params": {
                    "_meta": META | {"io.modelcontextprotocol/protocolVersion": "1900-01-01"}
                },
            },
            {"jsonrpc": "2.0", "id": 4, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/list",
                "params": {"_meta": {"io.modelcontextprotocol/protocolVersion": MODERN}},
            },
        ],
    )
    for result in (found["result"], listed["result"]):
        assert result["resultType"] == "complete"
        assert result["ttlMs"] >= 0
        assert result["cacheScope"] == "private"
    assert found["result"]["supportedVersions"] == [MODERN]
    assert old["error"]["code"] == -32022
    assert old["error"]["data"] == {"supported": [MODERN], "requested": "1900-01-01"}
    assert bare["error"]["code"] == missing["error"]["code"] == -32602


def test_broken_input_gets_an_error_and_the_next_request_an_answer(root: Path) -> None:
    broken: list[object] = [
        b"not json",
        b"\xff\xfe",
        b"[" * 100_000,
        b"x" * 2_000_000,
        [request(1, "tools/list")],
        {"jsonrpc": "2.0", "id": 2},
        {"jsonrpc": "2.0", "id": None, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": [1]},
        request(4, "resources/list"),
        request(5, "tools/call", name="rm", arguments={}),
        request(6, "tools/call", name="list_blocks", arguments=[1]),
        {"jsonrpc": "2.0", "method": "no/such/notification"},
        {"jsonrpc": "2.0", "id": 7, "result": {}},
        request(8, "tools/list"),
    ]
    replies = session(root, broken)
    codes = [reply.get("error", {}).get("code") for reply in replies]
    assert codes == [-32700] * 4 + [-32600] * 3 + [-32602, -32601, -32602, -32602, None]
    assert replies[-1]["result"]["tools"]


def test_only_the_revisions_that_are_followed_are_claimed(root: Path) -> None:
    def opened(version: str) -> str:
        params = {"protocolVersion": version, "capabilities": {}}
        opening = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": params}
        [reply] = session(root, [opening])
        return reply["result"]["protocolVersion"]

    for version in ("2025-11-25", "2025-06-18", "2024-11-05"):
        assert opened(version) == version
    # 2025-03-26 has batches, which are not read here.
    assert opened("2025-03-26") == "2025-11-25"


def test_ping_is_only_of_the_older_revisions(root: Path) -> None:
    early, modern = session(
        root, [{"jsonrpc": "2.0", "id": 1, "method": "ping"}, request(2, "ping")]
    )
    assert early["result"] == {}
    assert modern["error"]["code"] == -32601


def test_a_lone_surrogate_does_not_end_the_server(root: Path) -> None:
    half = "\ud800"
    version = META | {"io.modelcontextprotocol/protocolVersion": half}
    replies = session(
        root,
        [
            request(1, "tools/call", name=half, arguments={}),
            request(2, half),
            {"jsonrpc": "2.0", "id": half, "method": "tools/list", "params": {"_meta": META}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/list", "params": {"_meta": version}},
            call(5, "read_block", block=half),
            call(6, "list_blocks", lang=half),
            request(7, "tools/list"),
        ],
    )
    codes = [reply.get("error", {}).get("code") for reply in replies]
    assert codes == [-32602, -32601, -32600, -32022, None, None, None]
    assert replies[4]["result"]["isError"] and replies[5]["result"]["isError"]
    assert replies[6]["result"]["tools"]


# Two clients start two servers: 50 questions of each one's own and 50 that both answer.
WRITER = """
import sys, time
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from course_mcp_tools import Course

course = Course(Path(sys.argv[2]))
block, files = course.block({"block": "one"})
question = course.quiz(files).questions[0]
Path(sys.argv[2], sys.argv[3]).touch()
while not Path(sys.argv[2], "go").exists():
    time.sleep(0.001)
first = 0
for at in range(50):
    _ = course.record(block, question._replace(id=f"{sys.argv[3]}{at}"), "right", None)
    first += course.record(block, question._replace(id=f"both{at}"), "right", None)
print(first)
"""


def test_two_servers_at_once_lose_no_try(root: Path) -> None:
    writers = [
        subprocess.Popen(
            [sys.executable, "-c", WRITER, str(TOOLS), str(root), name],
            stdout=subprocess.PIPE,
            text=True,
        )
        for name in ("a", "b")
    ]
    until = time.monotonic() + 30
    while not all((root / name).exists() for name in ("a", "b")) and time.monotonic() < until:
        time.sleep(0.01)
    (root / "go").touch()
    said = [writer.communicate(timeout=60)[0] for writer in writers]
    assert [writer.returncode for writer in writers] == [0, 0]
    assert len(events(root)) == 150
    # Only one of the two gets the first try of a question that both answer.
    assert sum(int(count) for count in said) == 50


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("read_block", {}),
        ("read_block", {"block": 1}),
        ("read_block", {"block": "one", "file": "x"}),
        ("read_block", {"block": "one", "lang": "de"}),
        ("next_hint", {"block": "one", "item": 0}),
        ("next_hint", {"block": "one", "item": True}),
        ("submit_answer", {"block": "one", "question": "string-move"}),
        ("submit_answer", {"block": "one", "question": "string-move", "picks": ["nothing"]}),
        ("submit_answer", {"block": "one", "question": "string-move", "picks": []}),
        ("submit_answer", {"block": "one", "question": "say-why", "text": "  "}),
        ("submit_answer", {"block": "one", "question": "say-why", "picks": ["a"]}),
        ("submit_answer", {"block": "one", "question": "what-prints", "text": "x" * 20_000}),
    ],
)
def test_bad_arguments_record_and_reveal_nothing(
    root: Path, name: str, arguments: dict[str, object]
) -> None:
    error, said = one(root, name, **arguments)
    assert error
    assert not any(secret in said for secret in SECRETS[:-1])
    assert events(root) == []


def test_no_tool_shows_an_answer_before_a_try(root: Path) -> None:
    calls = [call(1, "list_blocks"), call(2, "read_block", block="one", lang="en")]
    calls.append(call(3, "list_questions", block="one", lang="en"))
    calls += [
        call(4 + at, "get_question", block="one", question=name, lang="en")
        for at, name in enumerate(TRIES)
    ]
    calls.append(call(20, "next_hint", block="one", item=1, lang="en"))
    replies = session(root, calls)
    said = "\n".join(text_of(reply) for reply in replies)
    assert not any(reply["result"]["isError"] for reply in replies), said
    for secret in SECRETS:
        assert secret not in said, secret
    # Course text stands between markers.
    assert '<data id="' in said
    for words in ("What does", "Body of one.", "Look at the owner."):
        inside = [part for part in said.split("<data id=")[1:] if words in part]
        assert inside, words
    assert "Second secret hint." not in said
    # The lines to order do not come in the order of the answer.
    ordered = text_of(replies[3 + list(TRIES).index("put-in-order")])
    lines = ["let mut n = 0;", "while n < 3 {", "n += 1;", "}"]
    places = [ordered.index(line) for line in lines]
    assert places != sorted(places)
    assert events(root) == []


def test_hints_come_one_at_a_time(root: Path) -> None:
    assert (
        "Second secret hint." in one(root, "next_hint", block="one", item=1, given=1, lang="en")[1]
    )
    assert one(root, "next_hint", block="one", item=1, given=2, lang="en")[0]
    assert one(root, "next_hint", block="one", item=2, lang="en")[0]


def test_a_try_is_recorded_before_the_answer_and_only_once_a_day(root: Path) -> None:
    error, said = one(
        root, "submit_answer", block="one", question="string-move", picks=["prints"], lang="en"
    )
    assert not error
    assert "wrong" in said
    assert "The value is moved." in said
    [event] = events(root)
    assert (event["type"], event["q"], event["result"]) == (
        "answer",
        "demo/one#string-move",
        "wrong",
    )
    assert event["pick"] == ["prints"]
    # A try that came through a client's model can be told from one made on the page.
    assert event["via"] == "mcp"
    # Now the answer is known: a later try is judged but not counted.
    error, said = one(
        root, "submit_answer", block="one", question="string-move", picks=["moved"], lang="en"
    )
    assert not error
    assert "not recorded" in said
    assert events(root) == [event]


@pytest.mark.parametrize(
    ("question", "answer"),
    [
        ("string-move", {"picks": ["moved"]}),
        ("what-prints", {"text": "a <b>  \n  c\n\n"}),
        ("bad-line", {"picks": ["3"]}),
        ("put-in-order", {"picks": ["let mut n = 0;", "while n < 3 {", "    n += 1;", "}"]}),
    ],
)
def test_what_code_can_check_is_judged(
    root: Path, question: str, answer: dict[str, object]
) -> None:
    assert not one(root, "submit_answer", block="one", question=question, lang="en", **answer)[0]
    assert [event["result"] for event in events(root)] == ["right"]


def test_an_open_answer_is_never_counted_as_learned(root: Path) -> None:
    error, said = one(
        root, "submit_answer", block="one", question="say-why", text="secret words", lang="en"
    )
    assert not error
    assert "one owner" in said
    assert [(event["type"], event["via"]) for event in events(root)] == [("try", "mcp")]
    stored = (root / "build" / "course-progress.json").read_text("utf-8")
    assert "secret words" not in stored
    assert "secret words" not in said


def test_the_page_reads_the_progress_file(root: Path) -> None:
    node = shutil.which("node")
    assert node, "node runs the scripts of the site"
    for question, answer in TRIES.items():
        assert not one(root, "submit_answer", block="one", question=question, **answer)[0]
    file = root / "build" / "course-progress.json"
    program = (
        "const {parse, text} = require(process.argv[1]);"
        "const content = require('fs').readFileSync(process.argv[2], 'utf8');"
        "if (text(parse(content)) !== content) throw new Error('not the form of the page');"
    )
    done = subprocess.run(
        [node, "-e", program, str(TOOLS / "course_progress.js"), str(file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize(
    "content",
    ["{broken", '{"format":"course-progress/3","events":[]}', '{"format":"course-progress/2"}'],
)
def test_a_progress_file_that_cannot_be_read_is_left_alone(root: Path, content: str) -> None:
    file = root / "build" / "course-progress.json"
    file.parent.mkdir()
    _ = file.write_text(content, "utf-8")
    error, said = one(root, "submit_answer", block="one", question="string-move", picks=["moved"])
    assert error
    assert "The value is moved." not in said
    assert file.read_text("utf-8") == content


def test_an_oversized_progress_file_is_refused_and_left_alone(root: Path) -> None:
    file = root / "build" / "course-progress.json"
    file.parent.mkdir()
    head = '{"format":"course-progress/2","events":[]}'
    content = head + " " * course_mcp_tools.LARGEST_PROGRESS
    _ = file.write_text(content, "utf-8")
    size = file.stat().st_size
    assert size > course_mcp_tools.LARGEST_PROGRESS
    error, said = one(root, "submit_answer", block="one", question="string-move", picks=["moved"])
    assert error is True
    assert "The value is moved." not in said
    assert file.stat().st_size == size
    assert file.read_text("utf-8") == content


def test_a_try_that_cannot_be_written_shows_no_answer(root: Path) -> None:
    _ = (root / "build").write_text("a file, not a folder\n", "utf-8")
    error, said = one(root, "submit_answer", block="one", question="string-move", picks=["moved"])
    assert error is True
    assert "could not be written" in said
    assert "The value is moved." not in said


def test_a_broken_file_gets_a_bare_error_and_the_server_goes_on(root: Path) -> None:
    _ = (root / "blocks" / "one" / "en.md").write_bytes(b"# one\n\n\xff\xfe secret\n")
    failed, listed = session(
        root, [call(1, "read_block", block="one", lang="en"), request(2, "tools/list")]
    )
    assert failed["error"] == {"code": -32603, "message": "Internal error"}
    assert listed["result"]["tools"]


@pytest.mark.parametrize("name", ["../one", "/etc", "one/../one", "nothing", ""])
def test_only_a_declared_block_is_read(root: Path, name: str) -> None:
    assert one(root, "read_block", block=name)[0]


@pytest.mark.skipif(sys.platform == "win32", reason="needs symbolic links")
def test_nothing_outside_the_course_is_read_or_written(root: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    shutil.move(root / "blocks" / "one", outside)
    (root / "blocks" / "one").symlink_to(outside, target_is_directory=True)
    error, said = one(root, "read_block", block="one", lang="en")
    assert error
    assert "Body of one." not in said
    (root / "blocks" / "one").unlink()
    shutil.move(outside, root / "blocks" / "one")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (root / "build").symlink_to(elsewhere, target_is_directory=True)
    assert one(root, "submit_answer", block="one", question="string-move", picks=["moved"])[0]
    assert list(elsewhere.iterdir()) == []


def test_a_solved_exercise_is_not_passed_on(root: Path) -> None:
    code = root / "blocks" / "one" / "code"
    code.mkdir()
    _ = (code / "ex_one.py").write_text(
        'def double(n: int) -> int:\n    """Exercise 1. Double."""\n    raise NotImplementedError\n',
        "utf-8",
    )
    solved = (
        "## Exercise 1\n\n### a\n\n```python\ndef double(n):\n    return n * 2\n```\n\n### b\n\nx\n"
    )
    _ = (root / "blocks" / "one" / "hints.en.md").write_text(solved, "utf-8")
    error, said = one(root, "next_hint", block="one", item=1, lang="en")
    assert error
    assert "n * 2" not in said


def test_a_course_without_quizzes(tmp_path: Path) -> None:
    course = tmp_path / "plain"
    write_course(course, manifest("plain", block("one")))
    error, said = one(course, "list_blocks", lang="en")
    assert not error
    assert "questions: 0" in said
    assert "no quiz" in one(course, "list_questions", block="one")[1]
    assert one(course, "submit_answer", block="one", question="x", text="y")[0]


def test_the_tools_open_no_connection(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **more: object) -> None:
        raise AssertionError("a connection")

    monkeypatch.setattr(socket, "socket", refuse)
    course = course_mcp_tools.Course(root)
    for name, arguments in [("list_blocks", {}), ("read_block", {"block": "one"})]:
        assert course.call(name, arguments)
    for question, answer in TRIES.items():
        assert course.call("submit_answer", {"block": "one", "question": question} | answer)


def test_many_calls_are_slowed_down(root: Path) -> None:
    replies = session(root, [call(at, "list_blocks") for at in range(1, 200)])
    assert replies[0]["result"]["isError"] is False
    assert replies[-1]["result"]["isError"] is True


@pytest.mark.parametrize("lang", ["en", "uk"])
def test_the_setup_text_says_who_sees_what_is_typed(root: Path, lang: str) -> None:
    done = subprocess.run(
        [
            sys.executable,
            str(TOOLS / "course.py"),
            "--root",
            str(root),
            "mcp",
            "--setup",
            "--lang",
            lang,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert {"en": "hosted", "uk": "в інтернеті"}[lang] in done.stdout
    assert {"en": "marked", "uk": "позначен"}[lang] in done.stdout
    assert str(root.resolve()) in done.stdout
