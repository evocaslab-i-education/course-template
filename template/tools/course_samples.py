"""Run the samples of the lessons and compare what they print with the output that the text shows.

A sample is a `python` fence with a `text` fence right after it (the code runs alone, as
`program.py`), or a `bash` fence whose lines are all `uv run python ...` or `cargo run ...`, with a
`text` fence as the next fence under the same heading. A line `...` in the shown output stands for
any lines. A sample that cannot run or prints something else each time says why, after the word
`text`: "```text not-run: the ids are random". A `cargo run` that names no package is about the
project that the learner writes, which is not here: it is listed as not run. Samples in
other languages are not looked at.

A sample runs without a shell and a keyboard, and is stopped when it takes too long or prints too
much. Python may connect only to this computer; cargo downloads nothing.
"""

from __future__ import annotations

import difflib
import os
import re
import select
import shlex
import signal
import subprocess
import tempfile
import time
from pathlib import Path
from typing import NamedTuple

from course_map import load
from markdown_it import MarkdownIt

PYTHON = ["uv", "run", "python"]
CARGO = ["cargo", "run"]
SECONDS = 30
# A first build of a Rust example comes before its run.
CARGO_SECONDS = 300
MOST_BYTES = 200_000
MOST_LINES = 20
SHELL = {"bash", "sh", "shell", "console"}
# The words of a shell that these commands do not need: a pipe, a redirect, a variable, a list.
SHELL_SIGNS = re.compile(r"[|&;<>$`*]")
NOT_RUN = "not-run:"
OWN_PROJECT = "`cargo run` without `-p` is for the learner's own project"
PACKAGE = re.compile(r"-p.*|--(?:package|bin|example|manifest-path)(?:=.*)?")
DOTS = {"...", "…"}
WAY_OUT = "write ```text not-run: <why>"
# Python reads this file at its start, from PYTHONPATH.
GUARD = '''"""No network for a sample: only this computer answers."""

import sys

HERE = {None, "", "localhost", "127.0.0.1", "::1", "0.0.0.0", "::", b"localhost", b"127.0.0.1"}


def guard(event, args):
    if event in {"socket.connect", "socket.sendto", "socket.sendmsg"}:
        address = args[1]
        host = address[0] if isinstance(address, tuple) else None
    elif event in {"socket.getaddrinfo", "socket.gethostbyname"}:
        host = args[0]
    else:
        return
    if host not in HERE:
        raise OSError("a sample has no network")


sys.addaudithook(guard)
'''


class Sample(NamedTuple):
    """Something to run, the output that the text shows, and the place of that output."""

    place: str
    language: str
    code: str
    info: str
    shown: str


class Found(NamedTuple):
    """What the samples of a course showed."""

    problems: list[str]
    skipped: list[str]
    ran: int


def samples(name: str, text: str) -> list[Sample]:
    """Return the samples of a lesson that show their output."""
    found: list[Sample] = []
    before = None
    near = False
    for token in MarkdownIt().parse(text):
        if token.type == "heading_open":
            before = None
        elif token.type == "fence":
            language = token.info.split()[0] if token.info.split() else ""
            if language == "text" and before is not None:
                kind = before.info.split()[0]
                commands = kind in SHELL and parsed(before.content) is not None
                if near or commands:
                    line = token.map[0] + 1 if token.map else 0
                    place = f"{name}: line {line}"
                    info = token.info.strip().removeprefix("text").strip()
                    found.append(Sample(place, kind, before.content, info, token.content))
            before = token if language in SHELL | {"python"} else None
            near = True
            continue
        near = False
    return found


def parsed(block: str) -> list[list[str]] | None:
    """Return the commands of a shell block, or None when one is not for this tool to run."""
    commands: list[list[str]] = []
    for line in block.splitlines():
        try:
            words = shlex.split(line.removeprefix("$ "), comments=True)
        except ValueError:
            return None
        if not words:
            continue
        if SHELL_SIGNS.search(line.removeprefix("$ ")):
            return None
        if words[:3] == ["uv", "run", "python"]:
            commands.append([*PYTHON, *words[3:]])
        elif words[:2] == ["cargo", "run"]:
            commands.append([*CARGO, "--quiet", "--locked", *words[2:]])
        else:
            return None
    return commands or None


def environment(root: Path, guard: Path) -> dict[str, str]:
    """Return the environment of a sample: the course's own, plain text, no network."""
    kept = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
    return kept | {
        "UV_PROJECT": str(root),
        "UV_OFFLINE": "1",
        "CARGO_NET_OFFLINE": "true",
        "CARGO_TERM_COLOR": "never",
        "NO_COLOR": "1",
        "PYTHON_COLORS": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(guard),
        # Output and errors come in the order of a terminal.
        "PYTHONUNBUFFERED": "1",
        "PYTHONUTF8": "1",
    }


def read(process: subprocess.Popen[bytes], seconds: float) -> tuple[bytes, str]:
    """Return what a process prints, and why it had to be stopped."""
    end = time.monotonic() + seconds
    late = f"stopped after {seconds} s"
    output = b""
    if process.stdout is None:
        return output, ""
    pipe = process.stdout.fileno()
    while True:
        if not select.select([pipe], [], [], max(0, end - time.monotonic()))[0]:
            return output, late
        part = os.read(pipe, 65536)
        if not part:
            break
        output += part
        if len(output) > MOST_BYTES:
            return output, f"stopped after {MOST_BYTES} bytes of output"
        if time.monotonic() > end:
            return output, late
    try:
        _ = process.wait(max(0, end - time.monotonic()))
    except subprocess.TimeoutExpired:
        return output, late
    return output, ""


def run(arguments: list[str], cwd: Path, env: dict[str, str], seconds: float) -> tuple[str, str]:
    """Run one command; return its output and what went wrong around it."""
    try:
        process = subprocess.Popen(  # noqa: S603 - the course's own samples, no shell
            arguments,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    except OSError as error:
        return "", f"cannot run {arguments[0]}: {error.strerror}"
    with process:
        try:
            output, stopped = read(process, seconds)
        finally:
            # Also the children: `uv run` starts Python as one.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                process.kill()
    return output.decode("utf-8", errors="replace").replace("\r\n", "\n"), stopped


def printed(root: Path, sample: Sample, scratch: Path) -> tuple[str, str]:
    """Run a sample; return its output without the folders of this machine, and what went wrong."""
    env = environment(root, scratch / "guard")
    if sample.language == "python":
        with tempfile.TemporaryDirectory(dir=scratch) as name:
            folder = Path(name)
            _ = (folder / "program.py").write_text(sample.code, encoding="utf-8")
            output, stopped = run([*PYTHON, "program.py"], folder, env, SECONDS)
            return output.replace(f"{folder}{os.sep}", ""), stopped
    outputs: list[str] = []
    for arguments in parsed(sample.code) or []:
        seconds = CARGO_SECONDS if arguments[0] == CARGO[0] else SECONDS
        output, stopped = run(arguments, root, env, seconds)
        outputs.append(output)
        if stopped:
            return "", stopped
    return "".join(outputs).replace(f"{root}{os.sep}", ""), ""


def lines(text: str) -> list[str]:
    """Return the lines without the spaces at their ends and the empty lines at the end."""
    return [line.rstrip() for line in text.rstrip().splitlines()]


def same(shown: list[str], output: list[str]) -> bool:
    """Say whether the shown lines are the output; a line of dots stands for any lines."""
    pattern = "".join(
        r"(?:.*\n)*" if line.strip() in DOTS else re.escape(line) + r"\n" for line in shown
    )
    return re.fullmatch(pattern, "".join(f"{line}\n" for line in output)) is not None


def difference(shown: list[str], output: list[str]) -> str:
    """Return the first lines that differ, `-` in the text and `+` from the program."""
    changes = list(difflib.unified_diff(shown, output, lineterm="", n=1))[2:]
    more = ["..."] if len(changes) > MOST_LINES else []
    return "\n".join(f"  {line[:200]}" for line in [*changes[:MOST_LINES], *more])


def refusal(sample: Sample) -> str:
    """Return why a sample can be neither run nor left out, or an empty string."""
    if sample.info == NOT_RUN:
        return f"say why it is not run: {WAY_OUT}"
    runs = sample.language == "python" or parsed(sample.code) is not None
    if runs or sample.info.startswith(NOT_RUN):
        return ""
    return f"only `uv run python` and `cargo run` lines are run here; {WAY_OUT}"


def reason(sample: Sample) -> str:
    """Return why a sample is left out: the reason in the text, or a command without a package."""
    if sample.info.startswith(NOT_RUN):
        return sample.info.removeprefix(NOT_RUN).strip()
    for arguments in (parsed(sample.code) or []) if sample.language in SHELL else []:
        own = arguments[: arguments.index("--")] if "--" in arguments else arguments
        if arguments[0] == CARGO[0] and not any(PACKAGE.fullmatch(word) for word in own):
            return OWN_PROJECT
    return ""


def compared(sample: Sample, output: str, stopped: str) -> str:
    """Return what is wrong with the output of a sample, or an empty string."""
    shown, real = lines(sample.shown), lines(output)
    if stopped:
        return stopped
    if same(shown, real):
        return ""
    says = "the sample prints something else (- the text, + the program)"
    return f"{says}\n{difference(shown, real)}"


def course_samples(root: Path) -> list[Sample]:
    """Return the samples of the course's own lessons, in every language."""
    course = load(root)
    found: list[Sample] = []
    for block in course["blocks"]:
        for lang in course["languages"]:
            file = root / "blocks" / block["id"] / f"{lang}.md"
            if file.is_file():
                found += samples(f"{block['id']}/{lang}.md", file.read_text(encoding="utf-8"))
    return found


def run_samples(root: Path) -> Found:
    """Run every sample of the course's own lessons, in every language."""
    root = root.resolve()
    problems: list[str] = []
    skipped: list[str] = []
    ran = 0
    # The languages of a lesson often share a command: it runs once.
    results: dict[tuple[str, str], tuple[str, str]] = {}
    with tempfile.TemporaryDirectory(prefix="course-samples-") as name:
        scratch = Path(name).resolve()
        (scratch / "guard").mkdir()
        _ = (scratch / "guard" / "sitecustomize.py").write_text(GUARD, encoding="utf-8")
        for sample in course_samples(root):
            problem = refusal(sample)
            why = "" if problem else reason(sample)
            if why:
                skipped.append(f"{sample.place}: not run: {why}")
                continue
            if not problem:
                ran += 1
                key = (sample.language, sample.code)
                if key not in results:
                    results[key] = printed(root, sample, scratch)
                problem = compared(sample, *results[key])
            if problem:
                problems.append(f"{sample.place}: {problem}")
    return Found(problems, skipped, ran)
