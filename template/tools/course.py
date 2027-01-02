#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["markdown-it-py>=3.0.0", "pygments>=2.19.0", "pyyaml>=6.0.2"]
# ///
"""Check a course (format `course/1`), build its site and print its changelog.

Usage:
    course.py check [--root DIR] [--json] the structure of course.yaml, the blocks and the paths
    course.py check EXERCISE | --saved    run an exercise's tests: <block>, <block>/<n> or a file
    course.py next                        the first exercise that is not passed
    course.py hint [EXERCISE | --saved]   one more hint of an exercise, never its solution
    course.py agent-help                  commands, exit codes and the JSON shape, for an AI agent
    course.py fixes [--root DIR]          run the tests: every `(fix)` exercise must still fail one
    course.py samples [--root DIR]        run the lessons' samples, compare with the shown output
    course.py answers [--root DIR]        warn about a shown code that solves an exercise
    course.py mistakes [--right FILE]     warn about a wrong answer that passes or gets no reason
    course.py stops FOLDER [--json]       where learners stop, from their share files
    course.py site [--root DIR] [--out D] static HTML in build/site, one tree per language
    course.py pack [BLOCK | --path ID]    study packs for an AI tutor, in build/packs
    course.py architecture [--check]      draw docs/architecture from its pictures.yaml
    course.py readable [--check]          make pictures and the README readable on GitHub
    course.py translated LANG BLOCK...    these texts follow the source now: `check` warns later
    course.py quiz --draft BLOCK          quiz.yaml from a block's self-check, with gaps to fill
    course.py task BLOCK/N --answers FILE check answers for the page (docs/tasks.md)
    course.py serve [--model NAME]        the site on 127.0.0.1 with feedback from a local model
    course.py mcp [--setup --lang uk]     tools for an AI client, MCP over stdio
    course.py pin ALIAS COMMIT            move a `uses` source to a commit
    course.py lock [--check]              write course.lock.json from the pins, or compare
    course.py public [--online]           what is declared public agrees with its pin, and opens
    course.py links                       open the public courses and `see` links without signing in
    course.py materials [--update]        count the materials' pages, report dead and changed links
    course.py changelog TAG [SINCE]       the release section from the commits' `changelog:` lines
    course.py roadmap check FILE          a roadmap over several courses (`roadmap/1`)
    course.py roadmap lock FILE [--check] write the lock beside it, or compare
    course.py roadmap site FILE [--out D] its page and the site of each course, in build/roadmap

`check` reads only this folder, so it cannot prove that the lock tells the truth about a source;
`lock --check` compares them (`--skip-unreadable`: only those this machine can read). `pin`, `lock`
and `site` read other course repos with git (your own access) and keep them in
~/.cache/course-tool. Environment: COURSE_CACHE (the cache folder),
COURSE_GIT_BASE (default https://github.com).
"""

import argparse
import re
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from course_agent import AGENT_HELP, check_json
from course_answers import shown_answers
from course_architecture import architecture
from course_check import check, quiz_lengths
from course_feedback import repository
from course_fixes import fix_problems
from course_map import LOCK_NAME, load, load_all
from course_markdown import QUIZ_FILE
from course_mcp import serve_mcp, setup_text
from course_measure import measure
from course_mistakes import mistakes, right_answers
from course_public import public_claims
from course_quiz import draft
from course_readable import readable
from course_roadmap import build as build_roadmap
from course_roadmap import check as check_roadmap
from course_roadmap import lock_file
from course_roadmap import lock_is_current as roadmap_lock_is_current
from course_roadmap import write_lock as write_roadmap_lock
from course_run import work
from course_samples import run_samples
from course_serve import DEFAULT_PORT, serve
from course_simple import nothing_to_try
from course_site import build_site
from course_sources import dead_courses, dead_links, git_bytes, lock_is_current, pin, write_lock
from course_stops import report_stops
from course_study import Wanted, local_files, write_packs
from course_tasks import run_task
from course_teaching import table
from course_translations import record_translation
from course_tutor import DEFAULT_URL, Tutor, model_address

CHANGE_LINE = re.compile(r"^changelog:[ \t]*(?P<text>.+?)\s*$", re.IGNORECASE | re.MULTILINE)
SEPARATOR = "\x1e"


def entries(messages: list[str]) -> list[str]:
    """Return the changelog lines of the messages, oldest first, without `none` lines."""
    found: list[str] = []
    for message in messages:
        match = CHANGE_LINE.search(message)
        if match is None:
            continue
        text = match.group("text")
        if not text.lower().startswith("none"):
            found.append(text)
    return found


def section(tag: str, day: str, lines: list[str]) -> str:
    """Render one release section of CHANGELOG.md."""
    body = "\n".join(f"- {line}" for line in lines) or "- No changes visible to students."
    return f"## {tag} ({day})\n\n{body}\n"


def git_output(root: Path, *arguments: str) -> str:
    """Run git in the course folder; an empty string when it fails."""
    return (git_bytes(root, *arguments) or b"").decode("utf-8")


def changelog(root: Path, tag: str, since: str) -> str:
    """Return the section for `tag`, from the commits since `since` or the last tag."""
    since = since or git_output(root, "describe", "--tags", "--abbrev=0").strip()
    rev_range = f"{since}..HEAD" if since else "HEAD"
    log = git_output(root, "log", "--reverse", f"--format=%B{SEPARATOR}", rev_range)
    messages = [message for message in log.split(SEPARATOR) if message.strip()]
    day = datetime.now(tz=UTC).strftime("%Y-%m-%d")
    return section(tag, day, entries(messages))


# The commands that `run_tool` runs.
TOOL_COMMANDS = {"pack", "quiz", "serve", "mcp", "next", "hint", "roadmap", "task", "stops"}


class Arguments(argparse.Namespace):
    """The parsed command line."""

    command: str = ""
    root: Path = Path()
    out: Path | None = None
    tag: str = ""
    since: str = ""
    alias: str = ""
    block: str = ""
    answers: str = ""
    why: bool = False
    start: int = 1
    path: str = ""
    lang: str = ""
    commit: str = ""
    strict: bool = False
    compare: bool = False
    draft: str = ""
    port: int = 0
    model: str = ""
    model_url: str = ""
    timeout: float = 0
    json: bool = False
    setup: bool = False
    skip_unreadable: bool = False
    exercise: str = ""
    saved: bool = False
    action: str = ""
    update: bool = False
    online: bool = False
    file: Path = Path()
    right: Path | None = None
    folder: Path = Path()
    others: tuple[Path, ...] | list[Path] = ()
    names: tuple[str, ...] | list[str] = ()


def add_exercise(parser: argparse.ArgumentParser) -> None:
    """Declare which exercise a command is about."""
    _ = parser.add_argument(
        "exercise", nargs="?", default="", help="<block>, <block>/<number> or a file of a block"
    )
    _ = parser.add_argument("--saved", action="store_true", help="the exercise you saved last")
    _ = parser.add_argument("--lang", default="", help="default: the language of the course")


def add_roadmap(parser: argparse.ArgumentParser) -> None:
    """Declare `roadmap check|lock|site FILE`."""
    actions = parser.add_subparsers(dest="action", required=True)
    for name, about in (
        ("check", "refuse unknown blocks, loops and a wrong order"),
        ("lock", "write the lock beside the roadmap from its pins"),
        ("site", "build the page of the roadmap and the site of each course"),
    ):
        action = actions.add_parser(name, help=about)
        _ = action.add_argument("file", type=Path, help="the roadmap, a YAML file")
        if name == "lock":
            _ = action.add_argument(
                "--check", dest="compare", action="store_true", help="compare, write nothing"
            )
        if name == "site":
            _ = action.add_argument("--out", type=Path, help="default: build/roadmap")
            _ = action.add_argument(
                "--strict", action="store_true", help="fail on a missing text or drawing"
            )


def run_roadmap(args: Arguments) -> int:
    """Check, lock or build a roadmap."""
    if args.action == "check":
        errors = check_roadmap(args.file)
        return report(errors, f"course roadmap check: {len(errors)} errors")
    if args.action == "lock":
        if args.compare:
            lock = lock_file(args.file).name
            differs = f"{lock} differs from the courses at their pins"
            errors = [] if roadmap_lock_is_current(args.file) else [differs]
            return report(errors, f"course roadmap lock: {len(errors)} errors")
        write_roadmap_lock(args.file)
        print(f"course roadmap lock: {lock_file(args.file)} follows the roadmap")
        return 0
    out = args.out or Path("build") / "roadmap"
    count = build_roadmap(args.file, out, strict=args.strict)
    print(f"roadmap: {count} courses in {out}")
    return 0


def report(errors: list[str], line: str) -> int:
    """Print the errors and a summary line; return the exit status."""
    for error in errors:
        print(error, file=sys.stderr)
    print(line)
    return 1 if errors else 0


def run_lock(root: Path, *, compare: bool, skip_unreadable: bool) -> int:
    """Write or compare the lock."""
    if compare:
        errors = (
            []
            if lock_is_current(root, skip_unreadable=skip_unreadable)
            else [f"{LOCK_NAME} differs from the sources at their pins"]
        )
        return report(errors, f"course lock: {len(errors)} errors")
    write_lock(root)
    print(f"course lock: {LOCK_NAME} follows course.yaml")
    return 0


def run_materials(root: Path, *, update: bool) -> int:
    """Count the materials and report their links."""
    found = measure(root, update=update)
    for note in found.notes:
        print(f"warning: {note}", file=sys.stderr)
    line = f"course materials: {found.links} links, {found.filled} counted"
    return report(found.problems, f"{line}, {len(found.problems)} errors")


def run_code(args: Arguments) -> int:
    """Run `fixes`, `samples`, `answers` or `mistakes`, which start programs of the course."""
    if args.command == "mistakes":
        tried = right_answers(args.root, args.right) if args.right else mistakes(args.root)
        for warning in tried.warnings:
            print(f"warning: {warning}", file=sys.stderr)
        counts = f"{tried.answers} answers tried, {len(tried.warnings)} warnings"
        return report([], f"course mistakes: {counts}")
    if args.command == "answers":
        shown = shown_answers(args.root)
        for line in [*shown.skipped, *(f"warning: {one}" for one in shown.warnings)]:
            print(line, file=sys.stderr)
        left = f"{len(shown.skipped)} blocks not tried, {len(shown.warnings)} warnings"
        return report([], f"course answers: {shown.tried} exercises tried, {left}")
    if args.command == "fixes":
        broken, total = fix_problems(args.root)
        return report(broken, f"course fixes: {total} exercises, {len(broken)} errors")
    found = run_samples(args.root)
    for line in found.skipped:
        print(line, file=sys.stderr)
    counts = f"{found.ran} run, {len(found.skipped)} not run, {len(found.problems)} errors"
    return report(found.problems, f"course samples: {counts}")


def run_architecture(root: Path, *, compare: bool) -> int:
    """Draw the pictures of the architecture page, or compare them."""
    errors, warnings = architecture(root, compare=compare)
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    return report(errors, f"course architecture: {len(errors)} errors")


def run_pack(args: Arguments) -> int:
    """Write the study packs that the command line names."""
    courses = load_all(args.root)
    lang = args.lang or courses[""]["language"]
    out = args.out or args.root / "build" / "packs" / lang
    lines = write_packs(args.root, courses, out, Wanted(args.block, args.path, lang))
    print("\n".join(lines))
    return 0


def run_draft(root: Path, name: str) -> int:
    """Write the quiz draft of a block; never over a file."""
    course = load_all(root)[""]
    if name not in {block["id"] for block in course["blocks"]}:
        message = f"quiz: no block {name} in course.yaml"
        raise SystemExit(message)
    text, count = draft(name, local_files(root, name), course["languages"])
    file = root / "blocks" / name / QUIZ_FILE
    try:
        with file.open("x", encoding="utf-8") as out:
            _ = out.write(text)
    except FileExistsError as error:
        message = f"quiz: {file} exists; nothing written"
        raise SystemExit(message) from error
    noun = "question" if count == 1 else "questions"
    print(f"quiz: {count} {noun} in {file}; write the ids and points marked TODO, then run check")
    return 0


def add_checks(add: Callable[..., argparse.ArgumentParser]) -> None:
    """Declare the commands that check one thing of the repo."""
    add_task(add("task", help="check the answers of an exercise of the page"))
    _ = add("fixes", help="run the tests of the `(fix)` exercises: one must fail")
    _ = add("samples", help="run the samples of the lessons, compare with the shown output")
    _ = add("answers", help="warn about a code of a lesson or quiz that solves an exercise")
    wrong = add("mistakes", help="warn about a wrong answer that passes or gets no reason")
    _ = wrong.add_argument(
        "--right", type=Path, metavar="FILE", help="try right answers instead: all must pass"
    )
    ranked = add("teaching", help="the blocks by the teaching rules they follow, lowest first")
    _ = ranked.add_argument("others", nargs="*", type=Path, help="more course folders")
    stopped = add("stops", help="where learners stop, from a folder of share files")
    _ = stopped.add_argument("folder", type=Path, help="the folder with the share files")
    _ = stopped.add_argument("--json", action="store_true", help="print the rows as JSON")
    drawing = add("architecture", help="draw docs/architecture")
    _ = drawing.add_argument(
        "--check", dest="compare", action="store_true", help="compare, write nothing"
    )


def add_link_commands(add: Callable[..., argparse.ArgumentParser]) -> None:
    """Declare `readable` and the commands that open links: `public`, `links` and `materials`."""
    shown = add("readable", help="make pictures and the README readable on GitHub")
    _ = shown.add_argument(
        "--check", dest="compare", action="store_true", help="compare, write nothing"
    )
    claims = add("public", help="compare what is declared public with the pins")
    _ = claims.add_argument(
        "--online", action="store_true", help="also open each one as a visitor (before a deploy)"
    )
    _ = add("links", help="open the public courses and `see` links without signing in")
    parser = add("materials", help="count the materials' pages, report dead and changed links")
    _ = parser.add_argument(
        "--update", action="store_true", help="take the new numbers of the changed pages"
    )


def add_serve(parser: argparse.ArgumentParser) -> None:
    """Declare the options of `serve`."""
    _ = parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    _ = parser.add_argument("--model", default="", help="default: the first model that runs here")
    _ = parser.add_argument(
        "--model-url", default=DEFAULT_URL, help="an OpenAI-compatible server on this machine"
    )
    _ = parser.add_argument("--timeout", type=float, default=180, help="seconds for a reply")


def add_mcp(parser: argparse.ArgumentParser) -> None:
    """Declare the options of `mcp`."""
    _ = parser.add_argument("--setup", action="store_true", help="print how to add it to a client")
    _ = parser.add_argument("--lang", default="", help="the language of --setup")


def run_mcp(args: Arguments) -> int:
    """Serve the tools, or print how to add them to a client."""
    if not args.setup:
        return serve_mcp(args.root)
    print(setup_text(args.root, args.lang or load(args.root)["language"]), end="")
    return 0


def run_block_tool(args: Arguments) -> int:
    """Draft a quiz, check the answers of an exercise of the page, or read share files."""
    if args.command == "stops":
        return report_stops(args.root, args.folder, as_json=args.json)
    if args.command == "quiz":
        return run_draft(args.root, args.draft)
    return run_task(args.root, args.exercise, args.lang, args.answers, told=(args.why, args.start))


def add_task(task: argparse.ArgumentParser) -> None:
    """Add the options of `task`."""
    _ = task.add_argument("exercise", help="<block>/<number>")
    _ = task.add_argument("--answers", required=True, help="a YAML or JSON file: line: answer")
    _ = task.add_argument("--start", type=int, default=1, help="which task, with changing data")
    _ = task.add_argument("--why", action="store_true", help="give the reasons, not only hints")
    _ = task.add_argument("--lang", default="", help="default: the language of the course")


def run_tool(args: Arguments) -> int:
    """Run a command that helps a learner or an author."""
    if args.command in {"check", "next", "hint"}:
        return work(args.root, args.command, args.exercise, args.lang, saved=args.saved)
    if args.command == "roadmap":
        return run_roadmap(args)
    if args.command == "pack":
        return run_pack(args)
    if args.command in {"quiz", "task", "stops"}:
        return run_block_tool(args)
    if args.command == "mcp":
        return run_mcp(args)
    tutor = Tutor(model_address(args.model_url), args.model, args.timeout)
    return serve(args.root, args.port, tutor)


def main(argv: list[str] | None = None) -> int:
    """Run one subcommand."""
    parser = argparse.ArgumentParser(description="Course tools for format course/1.")
    _ = parser.add_argument("--root", type=Path, default=Path(), help="the course folder")
    commands = parser.add_subparsers(dest="command", required=True)
    checker = commands.add_parser(
        "check", help="check the course, or with an exercise: run its tests"
    )
    _ = checker.add_argument("--json", action="store_true", help="print the findings as JSON")
    add_exercise(checker)
    add_exercise(commands.add_parser("hint", help="one more hint of an exercise"))
    following = commands.add_parser("next", help="the first exercise that is not passed")
    _ = following.add_argument("--lang", default="", help="default: the language of the course")
    _ = commands.add_parser("agent-help", help="commands and JSON shape, for an AI agent")
    add_checks(commands.add_parser)
    site = commands.add_parser("site", help="build the static site")
    _ = site.add_argument("--out", type=Path, help="default: build/site")
    _ = site.add_argument(
        "--strict",
        action="store_true",
        help="fail when a shared block cannot be read (for a deploy)",
    )
    pack = commands.add_parser(
        "pack", help="write study packs for an AI tutor: a block, a path or the whole course"
    )
    chosen = pack.add_mutually_exclusive_group()
    _ = chosen.add_argument("block", nargs="?", default="", help="default: the whole course")
    _ = chosen.add_argument("--path", default="", help="the blocks of one path and an index")
    _ = pack.add_argument("--lang", default="", help="default: the language of the course")
    _ = pack.add_argument("--out", type=Path, help="default: build/packs/<lang>")
    quiz = commands.add_parser("quiz", help="start a quiz from the self-check of a block")
    _ = quiz.add_argument("--draft", required=True, metavar="BLOCK")
    add_translated(commands.add_parser("translated", help="translations follow their source now"))
    add_serve(commands.add_parser("serve", help="the site here, with a local model (a draft)"))
    add_mcp(commands.add_parser("mcp", help="tools for an AI client (MCP over stdio)"))
    move = commands.add_parser("pin", help="move a `uses` source to a commit")
    _ = move.add_argument("alias")
    _ = move.add_argument("commit")
    lock = commands.add_parser("lock", help=f"write {LOCK_NAME} from the pins")
    _ = lock.add_argument(
        "--check", dest="compare", action="store_true", help="compare, write nothing"
    )
    _ = lock.add_argument(
        "--skip-unreadable",
        action="store_true",
        help="with --check: warn about a source without access and compare the others",
    )
    add_link_commands(commands.add_parser)
    log = commands.add_parser("changelog", help="print a release section")
    _ = log.add_argument("tag")
    _ = log.add_argument("since", nargs="?", default="")
    add_roadmap(commands.add_parser("roadmap", help="one goal over several courses"))
    args = parser.parse_args(argv, namespace=Arguments())
    if args.command == "site":
        out = args.out or args.root / "build" / "site"
        print(f"site: {build_site(args.root, out, strict=args.strict)} pages in {out}")
        return 0
    if args.command in {"changelog", "pin", "translated"}:
        return run_record(args)
    exercise = args.command == "check" and bool(args.exercise or args.saved)
    if exercise or args.command in TOOL_COMMANDS:
        return run_tool(args)
    if args.command in {"lock", "readable"}:
        return run_written(args)
    if args.command in {"links", "public"}:
        links = args.command == "links"
        return run_links(args.root) if links else run_public(args.root, online=args.online)
    return run_check(args)


def add_translated(parser: argparse.ArgumentParser) -> None:
    """Declare the arguments of `translated`."""
    _ = parser.add_argument("lang", help="the language of the translation")
    _ = parser.add_argument("names", nargs="+", metavar="BLOCK", help="or course.yaml")


def run_record(args: Arguments) -> int:
    """Run `pin` or `translated`, or print the section of a release."""
    if args.command == "pin":
        pin(args.root, args.alias, args.commit)
    elif args.command == "translated":
        count = record_translation(args.root, load(args.root), args.lang, list(args.names))
        print(f"course translated: {count} files recorded for {args.lang}")
    else:
        print(changelog(args.root, args.tag, args.since), end="")
    return 0


def run_written(args: Arguments) -> int:
    """Write the files of `lock` or `readable`, or compare them."""
    if args.command == "readable":
        return run_readable(args.root, compare=args.compare)
    return run_lock(args.root, compare=args.compare, skip_unreadable=args.skip_unreadable)


def run_readable(root: Path, *, compare: bool) -> int:
    """Write what a reader on GitHub needs, or list what is not up to date."""
    stale = readable(root, write=not compare)
    if compare:
        return report([f"{name}: stale" for name in stale], f"course readable: {len(stale)} stale")
    print("\n".join([*stale, f"course readable: {len(stale)} files written"]))
    return 0


def run_public(root: Path, *, online: bool) -> int:
    """Check what the course and its lock call public; say what is not proven."""
    found = public_claims(root, online=online)
    for line in found.unproven:
        print(f"not proven: {line}", file=sys.stderr)
    counts = f"{found.declared} declared public, {len(found.problems)} errors"
    return report(found.problems, f"course public: {counts}, {len(found.unproven)} not proven")


def run_links(root: Path) -> int:
    """Open what the course calls public, as a visitor: the only check that asks the network."""
    courses = load_all(root)
    dead = dead_courses(courses, repository(root, courses[""])) + dead_links(courses[""])
    return report(dead, f"course links: {len(dead)} errors")


def run_check(args: Arguments) -> int:
    """Run `check`, the course's code, `materials` or `architecture`, or print `agent-help`."""
    if args.command == "materials":
        return run_materials(args.root, update=args.update)
    if args.command == "architecture":
        return run_architecture(args.root, compare=args.compare)
    if args.command in {"fixes", "samples", "answers", "mistakes"}:
        return run_code(args)
    if args.command in {"agent-help", "teaching"}:
        listing = args.command == "teaching"
        print(table([args.root, *args.others]) if listing else AGENT_HELP, end="")
        return 0
    if args.json:
        return check_json(args.root)
    errors, warnings = check(args.root)
    warnings += nothing_to_try(args.root)
    for line in quiz_lengths(args.root, load_all(args.root)[""]).shares:
        print(line, file=sys.stderr)
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    return report(errors, f"course check: {len(errors)} errors, {len(warnings)} warnings")


if __name__ == "__main__":
    sys.exit(main())
