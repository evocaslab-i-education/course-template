"""What the course tool says to a program or an AI agent: `check --json` and `agent-help`."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, TypedDict

import yaml
from course_check import (
    catalogue_problems,
    check,
    file_problems,
    quiz_lengths,
    skill_problems,
)
from course_map import LOCK_NAME, load_all
from course_optional import order_problems
from course_readers import reader_warnings
from course_rounds import gap_warnings
from course_teaching import teaching_warnings, trial_findings
from course_terms import term_problems

if TYPE_CHECKING:
    from pathlib import Path

SCHEMA_VERSION = 1
COURSE_FILE = "course.yaml"
# The prefix of a message: `<block>: ...` or `<block>/<file>: ...`.
PLACE = re.compile(r"^(?P<block>[a-z0-9-]+)(?:/(?P<file>[\w.-]+))?: ")

AGENT_HELP = f"""course: check a course (format course/1), build its site, write study packs.

Commands (all take --root DIR before the command, default: the current folder):
  check [--json]            structure of course.yaml, the blocks and the paths
  check EXERCISE|--saved    run the tests of an exercise: <block>, <block>/<n> or a file
  next                      the first exercise that is not passed
  hint [EXERCISE|--saved]   one more hint of an exercise, never its solution
  site [--out D] [--strict] static pages in build/site
  pack [BLOCK | --path ID]  study packs for an AI tutor, in build/packs
  fixes                     run the tests: every `(fix)` exercise must still fail one
  samples                   run the lessons' samples, compare with the shown output
  answers                   warn about a shown code that solves an exercise
  mistakes [--right FILE]   warn about a wrong answer that passes or gets no reason
  teaching [COURSE...]      the blocks by the teaching rules they follow, lowest first
  stops FOLDER [--json]     where learners stop, from the share files they gave
  architecture [--check]    docs/architecture/*.svg from its pictures.yaml
  translated LANG BLOCK...  these texts follow the source now (after comparing them)
  quiz --draft BLOCK        quiz.yaml from a block's self-check, with gaps to fill
  serve [--model NAME]      the site here, feedback from a local model (draft; runs on)
  lock [--check]            write course.lock.json from the pins, or compare
  mcp [--setup]             tools for an AI client, MCP over stdio (runs on)
  pin ALIAS COMMIT          move a `uses` source to a commit
  links                     open the public `see` links
  changelog TAG [SINCE]     a release section from `changelog:` lines
  agent-help                this page

Exit codes: 0 ok (warnings allowed), 1 errors or an unreadable course, 2 wrong command line.

check --json prints one object on stdout:
  {{"schema_version": {SCHEMA_VERSION}, "ok": bool, "errors": int, "warnings": int,
    "findings": [{{"level": "error" | "warning", "code": str, "file": str | null,
                  "line": int | null, "message": str}}]}}
code: load (a file cannot be read), course (course.yaml entries), skill (names of skills),
order (order of a path), block (the files of a block), words (a word that texts for learners avoid,
and the course's own list under `terms`), teaching (the five rules and the trials), quiz (the
length of the quiz choices shows the right one, setting `quiz_length`).
`file` and `line` are null where not known.

Helping a learner: explain and give hints; do not write an exercise's solution.
"""


class Finding(TypedDict):
    """One error or warning of `check`."""

    level: str
    code: str
    file: str | None
    line: int | None
    message: str


def place(root: Path, code: str, message: str) -> tuple[str | None, int | None]:
    """Return the file and line a message of `check` is about, as far as it says."""
    if message.startswith(LOCK_NAME):
        return LOCK_NAME, None
    if code == "words" and (word := re.match(r"(?P<file>[\w./-]+):(?P<line>\d+): ", message)):
        return word["file"], int(word["line"])
    about_course = message.startswith(f"{COURSE_FILE}: ")
    if code not in {"block", "teaching"} or about_course:
        # A `quiz` message about the lengths names questions of several blocks: no one file.
        return (None if code == "quiz" and not about_course else COURSE_FILE), None
    found = PLACE.match(message)
    if found is None:
        return None, None
    block, name = found.group("block", "file")
    if name is None:
        missing = re.search(r": no ([a-z]+\.md)$", message)
        name = missing.group(1) if missing else None
        if name is None:
            return (f"blocks/{block}", None) if (root / "blocks" / block).is_dir() else (None, None)
    line = {"no title line": 1, "stale 'you need first' box": 3}.get(message[found.end() :])
    return f"blocks/{block}/{name}", line


def unreadable(error: BaseException) -> Finding:
    """Return the finding for a course that `check` cannot even read."""
    file: str | None = COURSE_FILE
    line: int | None = None
    message = f"{type(error).__name__}: {error}"
    if isinstance(error, SystemExit):
        message = str(error)
        file = LOCK_NAME if message.startswith(LOCK_NAME) else None
    elif isinstance(error, yaml.MarkedYAMLError) and error.problem_mark is not None:
        line = error.problem_mark.line + 1
    elif isinstance(error, OSError):
        file = None  # the message names it
    return Finding(level="error", code="load", file=file, line=line, message=message)


def findings(root: Path) -> list[Finding]:
    """Return what `check` finds, each with its group and place."""
    broken = (SystemExit, OSError, yaml.YAMLError, KeyError, TypeError, ValueError, AttributeError)
    try:
        errors, warnings = check(root)
        courses = load_all(root)
        files = file_problems(root, courses)
        skills = skill_problems(courses[""])
        lengths = quiz_lengths(root, courses[""])
        groups = {
            "quiz": {*lengths.errors, *lengths.warnings},
            # the catalogue's list holds the path order errors too, which belong to "order"
            "course": set(catalogue_problems(courses)) - set(order_problems(courses)[0]),
            "skill": {*skills[0], *skills[1]},
            "order": {
                message
                for part in (*order_problems(courses), gap_warnings(courses))
                for message in part
            },
            "block": {*files[0], *files[1], *reader_warnings(root, courses)},
            "words": {message for part in term_problems(root, courses[""]) for message in part},
            "teaching": {
                *teaching_warnings(root, courses[""]),
                *(message for part in trial_findings(root, courses[""]) for message in part),
            },
        }
    except broken as error:
        return [unreadable(error)]
    found: list[Finding] = []
    for level, messages in (("error", errors), ("warning", warnings)):
        for message in messages:
            code = next((code for code, group in groups.items() if message in group), "course")
            file, line = place(root, code, message)
            found.append(Finding(level=level, code=code, file=file, line=line, message=message))
    return found


def check_json(root: Path) -> int:
    """Print the findings as JSON; return the exit status of `check`."""
    found = findings(root)
    errors = sum(finding["level"] == "error" for finding in found)
    report = {
        "schema_version": SCHEMA_VERSION,
        "ok": errors == 0,
        "errors": errors,
        "warnings": len(found) - errors,
        "findings": found,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if errors else 0
