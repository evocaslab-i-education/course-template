"""`course.py serve`: the site of the course on 127.0.0.1, with feedback from a local model.

Only this machine reaches it. A request for feedback needs the address of the server as `Host` and
`Origin` and the token of this start, which stands in its own pages alone: another web page cannot
read it. Nothing that a learner types is written or printed.
"""

from __future__ import annotations

import hmac
import html
import json
import mimetypes
import secrets
import select
import signal
import socket
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, cast, final, override
from urllib.parse import unquote, urlsplit

from course_map import words
from course_mcp_tools import Course, RefusedError
from course_run import reasons
from course_site import build, served
from course_tutor import Address, Call, Point, Task, Tutor, TutorError, feedback, local_model

if TYPE_CHECKING:
    from types import FrameType

DEFAULT_PORT = 8737
SCRIPT = "course_tutor.js"
# The results of `course.py check`, for the pages that list exercises.
RESULTS = "/exercises.json"
LARGEST_REQUEST = 20_000
LONGEST_ANSWER = 4000
# Seconds between two looks whether the browser still waits, and for the next request to wait.
LOOK, HANDOVER = 0.1, 1.0
STATUS = {"none": 503, "remote": 403, "slow": 504, "unusable": 502}


@final
class Serving(ThreadingHTTPServer):
    """The server: the built site, its open questions and the model."""

    daemon_threads = True

    def __init__(
        self, port: int, root: Path, site: Path, tasks: dict[str, dict[str, Task]], tutor: Tutor
    ) -> None:
        """Listen on the loopback address only."""
        super().__init__(("127.0.0.1", port), Handler)
        self.root = root.resolve()
        self.site = site.resolve()
        # The open questions by language and by their name in the learner's log.
        self.tasks = tasks
        self.tutor = tutor
        self.token = secrets.token_urlsafe(32)
        self.busy = threading.Lock()

    @property
    def host(self) -> str:
        """Return the one `Host` that is served."""
        return f"127.0.0.1:{self.server_address[1]}"

    @override
    def handle_error(self, request: object, client_address: object) -> None:
        """Say that a request failed, without anything from it."""
        error = sys.exc_info()[0]
        print(
            f"serve: a request failed ({error.__name__ if error else 'unknown'})", file=sys.stderr
        )


def shown_address(address: Address) -> str:
    """Return where the answers go, as a person reads it."""
    host = f"[{address.host}]" if ":" in address.host else address.host
    return f"{host}:{address.port}"


def tag(token: str, lang: str, address: Address) -> str:
    """Return the script of a served page: the token and the words travel with it."""
    values = {"token": token, "lang": lang, **words("tutor", lang)}
    values["where"] = values["where"].replace("{address}", shown_address(address))
    data = " ".join(f'data-{key}="{html.escape(value)}"' for key, value in values.items())
    return f'<script src="/{SCRIPT}" defer {data}></script>\n'


@final
class Handler(BaseHTTPRequestHandler):
    """Files of the site, and one address for feedback."""

    server: Serving  # pyright: ignore[reportIncompatibleVariableOverride]
    # A client that sends nothing does not hold a thread for ever.
    timeout = 30
    server_version = "course"
    sys_version = ""

    @override
    def log_message(self, format: str, *args: object) -> None:
        """Log nothing: an address or an error could carry what a learner typed."""

    def reply(self, status: int, content: bytes, kind: str, *, body: bool = True) -> None:
        """Send one response."""
        self.send_response(status)
        for name, value in (
            ("Content-Type", kind),
            ("Content-Length", str(len(content))),
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
            ("X-Frame-Options", "DENY"),
            ("Referrer-Policy", "no-referrer"),
            ("Content-Security-Policy", "connect-src 'self'; frame-ancestors 'none'"),
        ):
            self.send_header(name, value)
        self.end_headers()
        if body:
            _ = self.wfile.write(content)

    def answer(self, status: int, value: dict[str, object]) -> None:
        """Send a JSON response."""
        self.reply(status, json.dumps(value).encode(), "application/json")

    def ours(self) -> bool:
        """Say whether a request names this server, so that no other name can be pointed at it."""
        origin = self.headers.get("Origin")
        return self.headers.get("Host") == self.server.host and origin in {
            None,
            f"http://{self.server.host}",
        }

    def results(self) -> bytes:
        """Return the exercise results of the progress file, why some failed, and where the course is."""
        try:
            events = cast("list[dict[str, object]]", Course(self.server.root).events()["events"])
        except (RefusedError, OSError):
            events = []
        kept = [event for event in events if event.get("type") == "exercise"]
        why = reasons(self.server.root)
        return json.dumps(
            {"root": self.server.root.as_posix(), "events": kept, "why": why}
        ).encode()

    def file(self) -> tuple[int, bytes, str]:
        """Return the file of the site that the request names."""
        missing = (404, b"not found\n", "text/plain")
        path = unquote(urlsplit(self.path).path)
        if path == f"/{SCRIPT}":
            script = served(Path(__file__).with_name(SCRIPT).read_bytes())
            return 200, script, "text/javascript"
        if path == RESULTS:
            return 200, self.results(), "application/json"
        if "\0" in path:
            return missing
        target = (self.server.site / (path.lstrip("/") or "index.html")).resolve()
        if not (target.is_relative_to(self.server.site) and target.is_file()):
            return missing
        content = target.read_bytes()
        kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if target.suffix == ".html" and b'id="exercises"' in content:
            meta = f'<meta name="course-results" content="{RESULTS}">\n'.encode()
            content = content.replace(b"</head>", meta + b"</head>", 1)
        if target.suffix == ".html" and b'data-type="open"' in content:
            # `en.html` and `due.en.html`.
            lang = target.stem.rpartition(".")[2]
            script = tag(self.server.token, lang, self.server.tutor.address).encode()
            content = content.replace(b"</head>", script + b"</head>", 1)
        if kind.startswith("text/"):
            kind += "; charset=utf-8"
        return 200, content, kind

    def send_file(self, *, body: bool) -> None:
        """Answer a `GET` or a `HEAD`."""
        if not self.ours():
            self.reply(403, b"forbidden\n", "text/plain", body=body)
            return
        self.reply(*self.file(), body=body)

    def do_GET(self) -> None:
        """Serve a file of the site."""
        self.send_file(body=True)

    def do_HEAD(self) -> None:
        """Serve the headers of a file."""
        self.send_file(body=False)

    def allowed(self) -> bool:
        """Say whether a request for feedback comes from a page of this start."""
        token = self.headers.get("X-Course-Token", "")
        return (
            self.ours()
            and self.headers.get("Origin") is not None
            and hmac.compare_digest(token.encode(), self.server.token.encode())
            and self.headers.get("Content-Type") == "application/json"
        )

    def asked(self) -> tuple[Task, str] | None:
        """Return the open question and the answer of a request."""
        length = self.headers.get("Content-Length", "")
        if not (length.isascii() and length.isdecimal()) or int(length) > LARGEST_REQUEST:
            return None
        try:
            value = cast("object", json.loads(self.rfile.read(int(length))))
        except (ValueError, RecursionError):
            return None
        if not isinstance(value, dict):
            return None
        sent = cast("dict[str, object]", value)
        name, lang, answer = sent.get("q"), sent.get("lang"), sent.get("answer")
        if not (isinstance(name, str) and isinstance(lang, str) and isinstance(answer, str)):
            return None
        task = self.server.tasks.get(lang, {}).get(name)
        if task is None or not answer.strip() or len(answer) > LONGEST_ANSWER:
            return None
        return task, answer

    def do_POST(self) -> None:
        """Ask the model about one open answer, one request at a time."""
        if self.path != "/tutor" or not self.allowed():
            self.answer(403, {"error": "forbidden"})
            return
        asked = self.asked()
        if asked is None:
            self.answer(400, {"error": "failed"})
            return
        # A call whose learner has just left ends within this time.
        if not self.server.busy.acquire(timeout=HANDOVER):
            self.answer(429, {"error": "busy"})
            return
        call = Call(self.server.tutor.seconds)
        try:
            points = self.asked_model(*asked, call)
        except TutorError as error:
            if not call.cancelled:
                self.answer(STATUS[error.code], {"error": error.code})
        else:
            self.answer(200, {"points": [point._asdict() for point in points]})
        finally:
            self.server.busy.release()

    def gone(self) -> bool:
        """Say whether the browser has closed the connection: a cancel, or the page was left."""
        connected = cast("socket.socket", self.connection)
        try:
            readable = select.select([connected], [], [], 0)[0]
            return bool(readable) and not connected.recv(1, socket.MSG_PEEK)
        except OSError:
            return True

    def asked_model(self, task: Task, answer: str, call: Call) -> list[Point]:
        """Ask the model, and stop it when nobody waits any more."""
        done = threading.Event()

        def watch() -> None:
            while not done.wait(LOOK):
                if self.gone():
                    call.cancel()
                    return

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            return feedback(self.server.tutor, task, answer, call)
        finally:
            done.set()
            watcher.join()


def prepare_server(root: Path, out: Path, port: int, tutor: Tutor) -> Serving:
    """Build the site into `out` and return the server of it."""
    site, _ = build(root, out)
    tasks = {
        lang: {
            f"{placed.key}#{question.id}": Task(
                question.prompt[lang],
                question.code,
                question.model[lang],
                [point[lang] for point in question.points],
            )
            for placed in quizzes
            for question in placed.quiz.questions
            if question.type == "open"
        }
        for lang, quizzes in site.quizzes.items()
    }
    return Serving(port, root, out, tasks, tutor)


def model_state(tutor: Tutor) -> str:
    """Return one line about the model, for the person who starts the server."""
    where = f"{tutor.address.host}:{tutor.address.port}"
    try:
        name = local_model(tutor, Call(5))
    except TutorError as error:
        if error.code == "remote":
            return f"no feedback: the model at {where} runs on another machine"
        return f"no feedback yet: no model answers at {where}; start one with `ollama serve`"
    return f"feedback from {name} at {where} (a draft)"


def stop(_number: int, _frame: FrameType | None) -> None:
    """Stop as Ctrl+C does, so that the built site is removed."""
    raise KeyboardInterrupt


def serve(root: Path, port: int, tutor: Tutor) -> int:
    """Serve the course until the person stops it."""
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            _ = signal.signal(cast("int", getattr(signal, name)), stop)
    with tempfile.TemporaryDirectory(prefix="course-serve-") as folder:
        try:
            server = prepare_server(root, Path(folder) / "site", port, tutor)
        except OSError as error:
            message = f"serve: cannot listen on port {port} ({error.strerror})"
            raise SystemExit(message) from error
        with server:
            print(f"serve: http://{server.host}/index.html (Ctrl+C stops)")
            print(f"serve: {model_state(tutor)}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print()
    return 0
