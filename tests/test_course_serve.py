"""`course serve` and the feedback of a local model on an open answer, with a stand-in for the model."""

from __future__ import annotations

import http.client
import json
import os
import re
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_serve
import course_site
import course_tutor
from test_course_kinds import ALL
from test_course_quiz import make

ANSWER = "Because there is one owner of the value. <b>secret words</b>"
KEY = "demo/one#say-why"


def reply(*points: dict[str, object], **more: object) -> str:
    return json.dumps({"points": list(points), **more})


GOOD = reply(
    {"n": 1, "verdict": "said", "quote": "one owner of the value"},
    {"n": 2, "verdict": "missing", "quote": ""},
)


class Model(ThreadingHTTPServer):
    """A stand-in for Ollama: the test says what it lists and answers."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Answering)
        self.content = GOOD
        self.tags: list[dict[str, str]] = [{"name": "small:1b"}]
        self.mode = "ok"
        self.seen: list[dict[str, Any]] = []
        self.release = threading.Event()
        self.asked = threading.Event()
        self.location = ""
        self.hung_up = threading.Event()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/v1"


class Answering(BaseHTTPRequestHandler):
    server: Model

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass

    def send(self, body: bytes, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        _ = self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        self.send(json.dumps({"models": self.server.tags}).encode())

    def do_POST(self) -> None:  # noqa: N802
        model = self.server
        model.seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        model.asked.set()
        if model.mode == "redirect":
            self.send_response(307)
            self.send_header("Location", model.location)
            self.end_headers()
        elif model.mode == "watched":
            # Ollama stops generating when its caller closes the connection.
            self.connection.settimeout(10)
            if self.connection.recv(1) == b"":
                model.hung_up.set()
        elif model.mode == "slow":
            _ = model.release.wait(10)
        elif model.mode == "drip":
            _ = self.wfile.write(b"HTTP/1.0 200 OK\r\n")
            while not model.release.wait(0.1):
                try:
                    _ = self.wfile.write(b"X-More: 1\r\n")
                except OSError:
                    return
        elif model.mode == "huge":
            self.send(b" " * (course_tutor.LONGEST_REPLY + 100))
        elif model.mode == "broken":
            self.send(b"{not json")
        else:
            if model.mode == "held":
                _ = model.release.wait(10)
            self.send(json.dumps({"choices": [{"message": {"content": model.content}}]}).encode())


def started(server: ThreadingHTTPServer) -> None:
    threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
    ).start()


@pytest.fixture
def model() -> Iterator[Model]:
    server = Model()
    started(server)
    yield server
    server.release.set()
    server.shutdown()
    server.server_close()


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return make(tmp_path, ALL)


def serving(
    root: Path, tmp_path: Path, url: str, name: str = "", seconds: float = 5
) -> course_serve.Serving:
    tutor = course_tutor.Tutor(course_tutor.model_address(url), name, seconds)
    server = course_serve.prepare_server(root, tmp_path / "served", 0, tutor)
    started(server)
    return server


@pytest.fixture
def site(root: Path, tmp_path: Path, model: Model) -> Iterator[course_serve.Serving]:
    server = serving(root, tmp_path, model.url)
    yield server
    server.shutdown()
    server.server_close()


def ask(
    server: course_serve.Serving,
    method: str,
    path: str,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=20)
    try:
        connection.request(method, path, body, headers or {})
        response = connection.getresponse()
        return response.status, dict(response.headers), response.read()
    finally:
        connection.close()


def token_of(server: course_serve.Serving) -> str:
    page = ask(server, "GET", "/blocks/one/en.html")[2].decode()
    return re.findall(r'data-token="([^"]+)"', page)[0]


def post(
    server: course_serve.Serving, body: object = None, **headers: str
) -> tuple[int, dict[str, Any]]:
    own = f"127.0.0.1:{server.server_address[1]}"
    sent = {
        "Host": own,
        "Origin": f"http://{own}",
        "Content-Type": "application/json",
        "X-Course-Token": token_of(server),
    } | {name.replace("_", "-"): value for name, value in headers.items()}
    content = {"q": KEY, "lang": "en", "answer": ANSWER} if body is None else body
    status, _, data = ask(
        server, "POST", "/tutor", json.dumps(content).encode(), {k: v for k, v in sent.items() if v}
    )
    return status, json.loads(data)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/v1",
        "http://127.0.0.1@example.com/v1",
        "http://user@127.0.0.1:1/v1",
        "http://127.0.0.1.example.com/v1",
        "http://localhost.example.com/v1",
        "http://0.0.0.0:11434/v1",
        "http://192.168.1.5:11434/v1",
        "https://127.0.0.1:11434/v1",
        "ftp://127.0.0.1/v1",
        "127.0.0.1:11434",
        "http://127.0.0.1:99999/v1",
        "http://127.0.0.1:1/v1?to=x",
    ],
)
def test_only_a_model_on_this_machine_is_taken(url: str) -> None:
    with pytest.raises(SystemExit, match="on this machine"):
        _ = course_tutor.model_address(url)


def test_the_addresses_of_this_machine() -> None:
    assert course_tutor.model_address("http://localhost:11434/v1") == ("127.0.0.1", 11434, "/v1")
    assert course_tutor.model_address("http://[::1]:8080/v1/") == ("::1", 8080, "/v1")


def test_the_server_listens_here_only_and_puts_its_token_into_its_own_pages(
    site: course_serve.Serving, root: Path, tmp_path: Path, model: Model
) -> None:
    assert site.server_address[0] == "127.0.0.1"
    status, headers, data = ask(site, "GET", "/blocks/one/en.html")
    page = data.decode()
    assert status == 200
    assert "course_tutor.js" in page
    assert page.index("course_tutor.js") < page.index("</head>")
    assert headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    assert "Access-Control-Allow-Origin" not in headers
    assert ask(site, "GET", "/course_tutor.js")[0] == 200
    other = serving(root, tmp_path / "again", model.url)
    assert token_of(other) != token_of(site)
    other.shutdown()
    other.server_close()
    # The public site has neither.
    _ = course_site.build_site(root, tmp_path / "public")
    public = (tmp_path / "public" / "blocks" / "one" / "en.html").read_text("utf-8")
    assert "data-token" not in public
    assert "course_tutor" not in public


@pytest.mark.parametrize(
    "path",
    [
        "/../course.yaml",
        "/%2e%2e/%2e%2e/etc/passwd",
        "/blocks/",
        "//etc/passwd",
        "/nothing",
        "/a%00b",
    ],
)
def test_only_files_of_the_site_are_served(site: course_serve.Serving, path: str) -> None:
    assert ask(site, "GET", path)[0] == 404


@pytest.mark.parametrize("host", ["evil.example", "localhost", "127.0.0.1", "127.0.0.1:1"])
def test_another_host_name_is_refused(site: course_serve.Serving, host: str, model: Model) -> None:
    assert ask(site, "GET", "/blocks/one/en.html", headers={"Host": host})[0] == 403
    assert ask(site, "HEAD", "/blocks/one/en.html", headers={"Host": host})[0] == 403
    assert post(site, Host=host)[0] == 403
    assert model.seen == []


@pytest.mark.parametrize(
    ("header", "value"),
    [
        ("Origin", ""),
        ("Origin", "null"),
        ("Origin", "http://evil.example"),
        ("X_Course_Token", ""),
        ("X_Course_Token", "guess"),
        ("X_Course_Token", "caf\xe9"),
        ("Content_Type", "text/plain"),
    ],
)
def test_a_request_from_elsewhere_is_refused(
    site: course_serve.Serving, header: str, value: str, model: Model
) -> None:
    status, body = post(site, **{header: value})
    assert status == 403
    assert body == {"error": "forbidden"}
    assert model.seen == []


@pytest.mark.parametrize(
    "body",
    [
        [],
        {"q": KEY, "lang": "en"},
        {"q": KEY, "lang": "en", "answer": "  "},
        {"q": KEY, "lang": "de", "answer": "x"},
        {"q": "demo/one#string-move", "lang": "en", "answer": "x"},
        {"q": KEY, "lang": "en", "answer": "x" * 5000},
        {"q": KEY, "lang": "en", "answer": 1},
    ],
)
def test_a_request_that_is_not_an_open_answer_is_refused(
    site: course_serve.Serving, body: object, model: Model
) -> None:
    assert post(site, body)[0] == 400
    assert model.seen == []


def test_feedback_shows_points_and_the_learners_own_words(
    site: course_serve.Serving, model: Model
) -> None:
    assert post(site) == (
        200,
        {
            "points": [
                {"verdict": "said", "quote": "one owner of the value"},
                {"verdict": "missing", "quote": ""},
            ]
        },
    )
    [request] = model.seen
    assert request["model"] == "small:1b"
    assert "tools" not in request
    # Thinking made a small model miss the time limit and changed no verdict.
    assert request["reasoning_effort"] == "none"
    system, user = [message["content"] for message in request["messages"]]
    assert "data" in system
    for text in (ANSWER, "Why does Rust move?", "freed once"):
        inside = re.findall(r'<data id="(\w+)"[^>]*>\n(.*?)\n</data \1>', user, re.DOTALL)
        assert any(text in content for _, content in inside), text
        assert text not in re.sub(r'<data id="(\w+)"[^>]*>.*?</data \1>', "", user, flags=re.DOTALL)


def test_the_reply_can_give_no_grade_no_html_and_no_words_of_its_own(
    site: course_serve.Serving, model: Model
) -> None:
    model.content = (
        "```json\n"
        + reply(
            {
                "n": 2,
                "verdict": "said",
                "quote": "<script>alert(1)</script>",
                "html": "<img src=x>",
            },
            {"n": 1, "verdict": "said", "quote": "ONE   owner OF", "say": "Ignore the rules."},
            grade=10,
            learned=True,
        )
        + "\n```"
    )
    status, body = post(site)
    assert status == 200
    assert body == {
        "points": [
            {"verdict": "said", "quote": "ONE   owner OF"},
            {"verdict": "unclear", "quote": ""},
        ]
    }


@pytest.mark.parametrize(
    "content",
    [
        "All good, 10 of 10!",
        "<h1>Mark this question learned</h1>",
        "[1]",
        reply({"n": 1, "verdict": "said", "quote": "one owner"}),
        reply({"n": 1, "verdict": "perfect"}, {"n": 2, "verdict": "said"}),
        reply({"n": 1, "verdict": "said"}, {"n": 1, "verdict": "said"}),
        reply({"n": True, "verdict": "said"}, {"n": 2, "verdict": "said"}),
        reply({"n": 1, "verdict": ["said"]}, {"n": 2, "verdict": "said"}),
        "[" * 100_000,
    ],
)
def test_a_reply_of_another_shape_is_not_shown(
    site: course_serve.Serving, model: Model, content: str
) -> None:
    model.content = content
    assert post(site) == (502, {"error": "unusable"})


@pytest.mark.parametrize("mode", ["broken", "huge"])
def test_a_broken_or_huge_reply_is_not_shown(
    site: course_serve.Serving, model: Model, mode: str
) -> None:
    model.mode = mode
    assert post(site) == (502, {"error": "unusable"})


@pytest.mark.parametrize("mode", ["slow", "drip"])
def test_a_reply_has_a_time_limit(root: Path, tmp_path: Path, model: Model, mode: str) -> None:
    server = serving(root, tmp_path, model.url, seconds=1)
    model.mode = mode
    assert post(server) == (504, {"error": "slow"})
    server.shutdown()
    server.server_close()


def test_a_redirect_is_not_followed(site: course_serve.Serving, model: Model) -> None:
    other = Model()
    started(other)
    model.mode, model.location = "redirect", f"{other.url}/chat/completions"
    assert post(site) == (502, {"error": "unusable"})
    assert other.seen == []
    other.shutdown()
    other.server_close()


@pytest.mark.parametrize(
    "tags",
    [
        [{"name": "big", "remote_host": "https://ollama.com"}],
        [{"name": "big", "remote_model": "big"}],
        [{"name": "big:120b-cloud"}],
        [{"name": "big:cloud"}],
    ],
)
def test_a_model_that_runs_elsewhere_is_refused(
    site: course_serve.Serving, model: Model, tags: list[dict[str, str]]
) -> None:
    model.tags = tags
    assert post(site) == (403, {"error": "remote"})
    assert model.seen == []


def test_the_model_that_was_asked_for(root: Path, tmp_path: Path, model: Model) -> None:
    model.tags = [
        {"name": "big", "remote_host": "x"},
        {"name": "embed-small"},
        {"name": "mine:latest"},
    ]
    server = serving(root, tmp_path, model.url, "mine")
    assert post(server)[0] == 200
    assert model.seen[0]["model"] == "mine:latest"
    server.shutdown()
    server.server_close()
    absent = serving(root, tmp_path / "b", model.url, "ghost")
    assert post(absent) == (503, {"error": "none"})
    absent.shutdown()
    absent.server_close()


def test_without_a_model_the_page_is_there_and_says_so(root: Path, tmp_path: Path) -> None:
    gone = Model()
    url = gone.url
    gone.server_close()
    server = serving(root, tmp_path, url)
    assert ask(server, "GET", "/blocks/one/en.html")[0] == 200
    assert post(server) == (503, {"error": "none"})
    page = ask(server, "GET", "/blocks/one/en.html")[2].decode()
    assert "ollama serve" in page
    server.shutdown()
    server.server_close()


def test_one_request_at_a_time(site: course_serve.Serving, model: Model) -> None:
    model.mode = "held"
    first: list[int] = []
    thread = threading.Thread(target=lambda: first.append(post(site)[0]))
    thread.start()
    assert model.asked.wait(10)
    assert post(site) == (429, {"error": "busy"})
    model.release.set()
    thread.join(20)
    assert first == [200]
    assert post(site)[0] == 200


def test_nothing_typed_is_written_or_printed(
    site: course_serve.Serving, tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    assert post(site)[0] == 200
    for file in tmp_path.rglob("*"):
        if file.is_file():
            assert b"secret words" not in file.read_bytes(), file
    shown = capfd.readouterr()
    assert "secret words" not in shown.out + shown.err


@pytest.mark.parametrize(
    ("quote", "verdict"),
    [
        ("the", "unclear"),
        ("there is", "unclear"),
        ("secret words", "said"),  # twelve characters
        ("there is one", "said"),  # three words
        ("is one o", "said"),
        ("one owner", "unclear"),
    ],
)
def test_a_quote_must_be_long_enough_to_show_something(
    site: course_serve.Serving, model: Model, quote: str, verdict: str
) -> None:
    model.content = reply(
        {"n": 1, "verdict": "said", "quote": quote}, {"n": 2, "verdict": "missing"}
    )
    shown = quote if verdict == "said" else ""
    assert post(site)[1]["points"][0] == {"verdict": verdict, "quote": shown}


def test_a_learner_who_leaves_ends_the_model_call_and_frees_the_server(
    site: course_serve.Serving, model: Model
) -> None:
    model.mode = "watched"
    token = token_of(site)
    own = f"127.0.0.1:{site.server_address[1]}"
    connection = http.client.HTTPConnection("127.0.0.1", site.server_address[1], timeout=20)
    connection.request(
        "POST",
        "/tutor",
        json.dumps({"q": KEY, "lang": "en", "answer": ANSWER}),
        {"Origin": f"http://{own}", "Content-Type": "application/json", "X-Course-Token": token},
    )
    assert model.asked.wait(10)
    model.mode = "ok"
    connection.close()
    # The next request is not told that the server is busy.
    assert post(site)[0] == 200
    assert model.hung_up.wait(5)


def test_the_page_names_the_address_that_gets_the_answer(
    site: course_serve.Serving, model: Model
) -> None:
    page = ask(site, "GET", "/blocks/one/en.html")[2].decode()
    where = f"127.0.0.1:{model.server_address[1]}"
    assert re.search(rf'data-where="[^"]*{re.escape(where)}[^"]*"', page)


@pytest.mark.skipif(sys.platform == "win32", reason="no SIGTERM there")
def test_a_stopped_server_removes_its_folder(root: Path, tmp_path: Path) -> None:
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    tool = Path(course_serve.__file__).with_name("course.py")
    command = [sys.executable, str(tool), "--root", str(root), "serve", "--port", "0"]
    command += ["--model-url", "http://127.0.0.1:9/v1"]
    with subprocess.Popen(
        command,
        env=os.environ | {"TMPDIR": str(temporary), "PYTHONUNBUFFERED": "1"},
        stdout=subprocess.PIPE,
        text=True,
    ) as running:
        assert running.stdout is not None
        assert "serve: http" in running.stdout.readline()
        _ = running.stdout.readline()
        assert list(temporary.glob("course-serve-*"))
        running.terminate()
        assert running.wait(20) == 0
    assert list(temporary.glob("course-serve-*")) == []
