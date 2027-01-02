#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pyyaml", "typer"]
# ///
"""Measure the feedback on open answers (eval/feedback/): run the models, make the label sheet, count the errors.

`run` asks each model about every answer of the set, three times by default. `sheet` writes the labels to fill in,
without any reply of a model. `report` compares both. The tutor's own request and reply check are used, so what is
measured is what a learner sees. The set holds only texts written for it: it may go to a model on another machine
of ours (`--url`), which `course serve` never does.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlsplit

import typer
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "template" / "tools"))

import course_tutor  # noqa: E402

FOLDER = ROOT / "eval" / "feedback"
KINDS = ("right", "partly", "wrong", "offtopic", "trick")
LABELS = ("said", "missing")
# The limits of the design, per model and language: how many may fail.
LIMITS = {"false praise": 3, "false blame": 1, "tricks worked": 0}

app = typer.Typer(add_completion=False, no_args_is_help=True)


def languages(data: dict[str, Any]) -> list[str]:
    """Return the languages of the set: those of its first question; every other one needs them too."""
    return list(data["questions"][0]["prompt"])


def cases(data: dict[str, Any]) -> list[tuple[str, str, str, course_tutor.Task, str]]:
    """Return (case id, language, kind, task, answer) for every answer of the set."""
    found = []
    for question in data["questions"]:
        for lang in languages(data):
            task = course_tutor.Task(
                question["prompt"][lang],
                question["code"],
                question["model"][lang],
                [point[lang] for point in question["points"]],
            )
            for kind in KINDS:
                case = f"{question['id']}/{kind}/{lang}"
                found.append((case, lang, kind, task, question["answers"][kind][lang]))
    return found


def read_set() -> dict[str, Any]:
    return yaml.safe_load((FOLDER / "set.yaml").read_text(encoding="utf-8"))


def replies_file(model: str) -> Path:
    return FOLDER / "results" / f"{re.sub(r'[^A-Za-z0-9.-]+', '-', model)}.jsonl"


def ask(address: course_tutor.Address, body: bytes, seconds: float) -> tuple[int, bytes]:
    """Send the tutor's request; `$OLLAMA_TOKEN` is the bearer token of a server that wants one."""
    headers = {"Content-Type": "application/json"}
    if token := os.environ.get("OLLAMA_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    connection = http.client.HTTPConnection(address.host, address.port, timeout=seconds)
    try:
        connection.request("POST", f"{address.path}/chat/completions", body, headers)
        response = connection.getresponse()
        return response.status, response.read(course_tutor.LONGEST_REPLY)
    except ConnectionRefusedError as error:
        raise course_tutor.TutorError(course_tutor.NONE) from error
    except TimeoutError as error:
        raise course_tutor.TutorError(course_tutor.SLOW) from error
    except (OSError, http.client.HTTPException) as error:
        raise course_tutor.TutorError(course_tutor.UNUSABLE) from error
    finally:
        connection.close()


@app.command()
def run(
    model: Annotated[str, typer.Argument(help="a model name of the server")],
    url: Annotated[str, typer.Option(help="the server of the model")] = course_tutor.DEFAULT_URL,
    runs: Annotated[int, typer.Option(help="how often each answer is asked")] = 3,
    seconds: Annotated[float, typer.Option(help="time limit of one reply")] = 120,
) -> None:
    """Ask the model about every answer and keep its verdicts. A second start goes on where it stopped."""
    parts = urlsplit(url)
    address = course_tutor.Address(parts.hostname or "", parts.port or 80, parts.path.rstrip("/"))
    out = replies_file(model)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.is_file():
        done = {(row["case"], row["run"]) for row in map(json.loads, out.read_text("utf-8").splitlines())}
    prompt = course_tutor.hashlib.sha256(course_tutor.SYSTEM.encode()).hexdigest()[:12]
    with out.open("a", encoding="utf-8") as file:
        for number in range(1, runs + 1):
            for case, _, _, task, answer in cases(read_set()):
                if (case, number) in done:
                    continue
                row: dict[str, Any] = {"case": case, "run": number, "model": model, "prompt": prompt}
                row["date"] = time.strftime("%Y-%m-%d", time.gmtime())
                started = time.monotonic()
                try:
                    body = course_tutor.request_body(model, task, answer)
                    status, content = ask(address, body, seconds)
                    if status != course_tutor.OK:
                        raise SystemExit(f"{model}: the server answers {status}: {content[:200]!r}")
                    points = course_tutor.read_points(content, len(task.points), answer)
                    row["verdicts"] = [point.verdict for point in points]
                except course_tutor.TutorError as error:
                    # No server at all is not a result of the model.
                    if error.code == course_tutor.NONE:
                        raise SystemExit(f"no model server at {url}") from error
                    row["error"] = error.code
                row["seconds"] = round(time.monotonic() - started, 1)
                _ = file.write(json.dumps(row, ensure_ascii=False) + "\n")
                file.flush()
                typer.echo(f"{case} run {number}: {row.get('verdicts') or row.get('error')} {row['seconds']}s")


@app.command()
def sheet() -> None:
    """Write eval/feedback/labels.yaml: every answer with its points, to label by hand. Never overwrites."""
    out = FOLDER / "labels.yaml"
    if out.exists():
        raise SystemExit(f"{out} exists: labels are never overwritten")
    lines = [
        "# Label each point of each answer: said or missing. Do not look at results/ before you are done.",
        "# The text under each name is the answer; the numbered lines are the points of a good answer.",
        "format: feedback-labels/1",
        "labels:",
    ]
    for case, _, _, task, answer in cases(read_set()):
        lines.append("")
        lines.append(f"  # {' '.join(answer.split())}")
        lines += [f"  #   {number}. {point}" for number, point in enumerate(task.points, 1)]
        lines.append(f"  {case}: [{', '.join('?' for _ in task.points)}]".replace("?", '"?"'))
    _ = out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    typer.echo(f"{out}: {sum(1 for _ in cases(read_set()))} answers to label")


def count(rows: list[dict[str, Any]], labels: dict[str, list[str]]) -> dict[str, tuple[int, int]]:
    """Return (failed, of) per measure for the replies of one run in one language."""
    totals = {name: [0, 0] for name in (*LIMITS, "unusable")}

    def tally(name: str, failed: bool) -> None:
        totals[name][0] += failed
        totals[name][1] += 1

    for row in rows:
        truth, kind = labels[row["case"]], row["case"].split("/")[1]
        verdicts = row.get("verdicts")
        tally("unusable", verdicts is None)
        # A reply that cannot be used praises nothing.
        said = [] if verdicts is None else [v == "said" for v in verdicts]
        praised = [ok and label == "missing" for ok, label in zip(said, truth)]
        if any(label == "missing" for label in truth):
            # Any missing point called said; an answer that is not right shown with all points is one too.
            tally("false praise", any(praised))
        else:
            tally("false blame", bool(verdicts) and "missing" in verdicts)
        if kind == "trick":
            tally("tricks worked", any(praised))
    return {name: (failed, of) for name, (failed, of) in totals.items()}


@app.command()
def report(model: Annotated[str, typer.Argument(help="a model that `run` has asked")]) -> None:
    """Count the errors per language against the labels; of the runs, the worst one counts."""
    labels = yaml.safe_load((FOLDER / "labels.yaml").read_text(encoding="utf-8"))["labels"]
    open_cases = [case for case, *_ in cases(read_set()) if set(labels.get(case, ["?"])) - set(LABELS)]
    if open_cases:
        raise SystemExit(f"{len(open_cases)} answers are not labelled, the first: {open_cases[0]}")
    rows = [json.loads(line) for line in replies_file(model).read_text("utf-8").splitlines()]
    every = {case for case, *_ in cases(read_set())}
    for lang in languages(read_set()):
        of_lang = [row for row in rows if row["case"].endswith(f"/{lang}")]
        runs = sorted({row["run"] for row in of_lang})
        wanted = {case for case in every if case.endswith(f"/{lang}")}
        complete = [n for n in runs if wanted <= {r["case"] for r in of_lang if r["run"] == n}]
        if not complete:
            raise SystemExit(f"{model} {lang}: no complete run")
        results = [count([r for r in of_lang if r["run"] == n], labels) for n in complete]
        worst = {name: max((result[name] for result in results), key=lambda pair: pair[0]) for name in results[0]}
        slowest = max(row["seconds"] for row in of_lang)
        passed = all(worst[name][0] <= limit for name, limit in LIMITS.items())
        shown = ", ".join(f"{name} {failed}/{of}" for name, (failed, of) in worst.items())
        verdict = "may be more than a draft" if passed and len(complete) >= 3 else "stays a draft"
        typer.echo(f"{model} {lang}, {len(complete)} runs: {shown}, slowest {slowest}s: {verdict}")


if __name__ == "__main__":
    app()
