"""`check <exercise>`, `next` and `hint`: work on an exercise, from a terminal or an editor.

An exercise is `<block>`, `<block>/<number>` or a file of a block. A result is an event of the
progress file (`course-progress/2`, see course_mcp_tools.py): type `exercise`, `q`
`<course>/<slot>#exercise-<n>` and `result`; a shown hint is an event of type `hint` with its
number. A site keeps both and counts neither. A hint comes from `hints.<lang>.md`, one at a time,
never one that holds a solution.
"""

from __future__ import annotations

import ast
import os
import re
import secrets
import time
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, NamedTuple, cast, final

from course_exercises import LOOSE_MARK, Exercise, exercises, is_test
from course_fixes import FAILED, command
from course_limit import SECONDS, Stopped, in_words, run_limited
from course_map import words
from course_markdown import study_items
from course_mcp_tools import LOCK, Course, RefusedError, locked
from course_slips import Unreadable, decimal_comma, unreadable
from course_study import HINTS, local_files
from course_tree import progress_key, was_keys

if TYPE_CHECKING:
    from course_map import Block

TOOL = "uv run --script tools/course.py"
# How much newer than course.yaml a file must be to count as saved by the learner, not by git.
EDITED = 5.0
LONGEST_MESSAGE = 1000
# A message of a test in several languages: `UA: <text> EN: <text> RU: <text>`, in any order.
MARK = re.compile("(?<![\\w./-])(UA|UK|EN|RU)[ \t]*[:\uff1a]")
# What may stand between the two halves: a slash, a bar, a semicolon or a dash.
BETWEEN = re.compile("\\s*[/|;]+$|\\s+[\u2014\u2013-]+$")
PASSED = {
    ".py": re.compile(r"^PASSED \S*::test_exercise_(\d+)(?!\d)", re.MULTILINE),
    ".rs": re.compile(r"^test (?:\S*::)?exercise_(\d+)(?!\d).*\.\.\. ok$", re.MULTILINE),
}
# One failed test in what pytest (`--tb=short`) and cargo print.
SECTION = {
    # The values of a parametrized test may hold spaces.
    ".py": re.compile(r"^_{2,} (?:\w+\.)*test_exercise_(\d+)(?!\d).* _{2,}$", re.MULTILINE),
    ".rs": re.compile(r"^---- (?:\S*::)?exercise_(\d+)(?!\d)\S* stdout ----$", re.MULTILINE),
}
# What pytest prints after the last failed test.
SECTION_END = re.compile(r"^(?:=+ |-+ Captured )", re.MULTILINE)
PY_FRAME = re.compile(r"^(blocks/[^:\n]+\.py):(\d+): ", re.MULTILINE)
PY_ERROR = re.compile(r"^E +(.+)$", re.MULTILINE)
PY_SYNTAX = re.compile(r'^E? *File "([^"\n]+)", line (\d+)', re.MULTILINE)
# A message of a panic may hold several lines; these start what cargo prints after it.
RUST_END = r"(?=\n(?:note: |  left: |failures:|stack backtrace:)|\Z)"
RUST_PANIC = re.compile(rf"panicked at ([^:\n]+):(\d+):\d+:\n([\s\S]*?){RUST_END}")
RUST_ERROR = re.compile(r"^(error.*)\n *--> ([^:\n]+):(\d+):", re.MULTILINE)


class Failure(NamedTuple):
    """Where a test or a build stopped, and why."""

    file: str
    line: int
    message: str
    # The rule that the test checks, in the learner's language: the mark `why` (course_why.py).
    why: str = ""
    # The run was ended before this exercise had a result: nothing to keep.
    unknown: bool = False


class Target(NamedTuple):
    """One exercise of this course."""

    block: Block
    item: Exercise
    files: dict[str, bytes]

    @property
    def file(self) -> str:
        """Return the path of its file from the course folder."""
        return f"blocks/{self.block['id']}/{self.item.file}"

    @property
    def name(self) -> str:
        """Return `<block>/<number>`."""
        return f"{self.block['id']}/{self.item.number}"

    @property
    def line(self) -> int:
        """Return the line of its function."""
        text = self.files[self.item.file].decode("utf-8", errors="replace")
        found = re.search(rf"\b(?:def|fn)\s+{self.item.name}\b", text)
        return text.count("\n", 0, found.start()) + 1 if found else 1


def returns_nothing(source: str, name: str) -> bool:
    """Tell whether a Python function promises a value in its header and never returns one."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return False
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef)
    found = [node for node in ast.walk(tree) if isinstance(node, kinds) and node.name == name]
    if len(found) != 1:
        return False
    promised = found[0].returns
    if promised is None or (isinstance(promised, ast.Constant) and promised.value is None):
        return False
    inside: list[ast.AST] = list(found[0].body)
    while inside:
        node = inside.pop()
        # `raise` is the stub, or an exercise about errors: nothing to say about a result.
        if isinstance(node, (ast.Yield, ast.YieldFrom, ast.Raise)):
            return False
        if isinstance(node, ast.Return) and node.value is not None:
            return False
        # The `return` of a function inside is not its own.
        if not isinstance(node, (*kinds, ast.Lambda, ast.ClassDef)):
            inside += ast.iter_child_nodes(node)
    return True


def said(body: str, reasons: tuple[str, ...]) -> str:
    """Return the whole message of the first error of a pytest section, also over several lines."""
    first = PY_ERROR.search(body)
    if not first:
        return "failed"
    lines = [first[1]]
    # Without a message the line is the `assert` itself, and what follows explains its values.
    if not first[1].startswith("assert "):
        # On the first level of `E` lines these start something else than the message.
        ends = tuple(f"E   {end}" for end in ("assert ", *(f"{label}: " for label in reasons)))
        for line in body[first.end() :].split("\n")[1:]:
            if not line.startswith("E") or line.startswith(ends):
                break
            lines.append(line[6:] if line.startswith("E     ") else line[4:])
    return "\n".join(lines).strip()


def in_language(message: str, lang: str) -> str:
    """Return one language of a message with marks of two or more; any other message as it is."""
    # The last of each: values that stand before the message may hold a mark too.
    codes = {"UA": "uk", "UK": "uk", "EN": "en", "RU": "ru"}
    marks = {codes[str(found[1])]: found for found in MARK.finditer(message)}
    # A translation that is missing is not hidden: the whole message is shown.
    if len(marks) <= 1 or lang not in marks:
        return message
    first = min(found.start() for found in marks.values())
    chosen = marks[lang]
    after = [found.start() for found in marks.values() if found.start() > chosen.start()]
    end = min(after, default=len(message))
    half = BETWEEN.sub("", message[chosen.end() : end].strip())
    if not half:
        return message
    return " ".join(f"{message[:first]} {half}".split())


def shortened(message: str) -> str:
    """Return a message that is not longer than the limit, cut at a word and marked as cut."""
    if len(message) <= LONGEST_MESSAGE:
        return message
    kept = message[: LONGEST_MESSAGE + 1].rsplit(maxsplit=1)[0]
    return f"{kept[:LONGEST_MESSAGE].rstrip()} …"


def untraced(body: str, label: str, reasons: tuple[str, ...]) -> Failure | None:
    """Return the failure of `pytest.fail(..., pytrace=False)`: the message, without a place."""
    lines = SECTION_END.split(body)[0].strip().splitlines()
    starts = tuple(f"{one}: " for one in reasons)
    message = "\n".join(line for line in lines if not line.startswith(starts)).strip()
    why = next((line for line in lines if label and line.startswith(f"{label}: ")), "")
    return Failure("", 0, message, why) if message else None


def outcomes(
    suffix: str, output: str, label: str = "", reasons: tuple[str, ...] = ()
) -> tuple[set[int], dict[int, Failure]]:
    """Return the exercises that passed, and where the first test of each other one stopped.

    `label` starts the reason in the learner's language, `reasons` those of every language.
    """
    failed: dict[int, Failure] = {}
    starts = list(SECTION[suffix].finditer(output))
    for index, start in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(output)
        body = output[start.end() : end]
        number = int(start[1])
        if suffix == ".rs":
            panic = RUST_PANIC.search(body)
            if panic:
                _ = failed.setdefault(number, Failure(panic[1], int(panic[2]), panic[3].strip()))
            continue
        frames = list(PY_FRAME.finditer(body))
        why = re.search(rf"^E +({re.escape(label)}: .+)$", body, re.MULTILINE) if label else None
        if frames:
            last = frames[-1]
            message = said(body, reasons)
            _ = failed.setdefault(
                number, Failure(last[1], int(last[2]), message, why[1] if why else "")
            )
            continue
        told = untraced(body, label, reasons)
        if told:
            _ = failed.setdefault(number, told)
    for number in map(int, FAILED[suffix].findall(output)):
        _ = failed.setdefault(number, Failure("", 0, "the test failed"))
    passed = set(map(int, PASSED[suffix].findall(output))) - set(failed)
    return passed, failed


def stopped_at(output: str) -> Failure | None:
    """Return where a stopped program was while its test file was read."""
    error = PY_ERROR.search(output)
    frames = list(PY_FRAME.finditer(output))
    if error and "course-stop " in error[1] and frames:
        return Failure(frames[-1][1], int(frames[-1][2]), error[1])
    return None


def broken(root: Path, suffix: str, output: str) -> Failure:
    """Return why no test ran: a build or syntax error, else the last line of the output."""
    if suffix == ".rs":
        error = RUST_ERROR.search(output)
        if error:
            return Failure(error[2], int(error[3]), error[1])
    else:
        stopped = stopped_at(output)
        if stopped:
            return stopped
        places = list(PY_SYNTAX.finditer(output))
        if places:
            path, line = Path(places[-1][1]), int(places[-1][2])
            if path.is_relative_to(root):
                path = path.relative_to(root)
            errors = PY_ERROR.findall(output)
            return Failure(path.as_posix(), line, errors[-1] if errors else "cannot be read")
    lines = [line for line in output.splitlines() if line.strip()]
    return Failure("", 0, "the tests did not run: " + (lines[-1] if lines else "no output"))


def reader_language(languages: list[str]) -> str:
    """Return the course language the reader asked the machine for; empty when it says nothing.

    `COURSE_LANG` first, then the locale in the order POSIX reads it.
    """
    for name in ("COURSE_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        if value := os.environ.get(name, ""):
            code = re.split(r"[_.@-]", value)[0].lower()
            return code if code in languages else ""
    return ""


@final
class Work:
    """The exercises of this course and what the progress file says about them."""

    def __init__(self, root: Path, lang: str) -> None:
        """Read the course; `lang` is empty for the reader's language."""
        self.course = Course(root)
        self.root = self.course.root
        data = self.course.course
        self.lang = lang or reader_language(data["languages"]) or data["language"]
        if self.lang not in data["languages"]:
            message = f"`--lang` must be one of: {', '.join(data['languages'])}"
            raise SystemExit(message)
        self.say = words("run", self.lang)
        # What the commands in an answer end with, so that the next one speaks the same language.
        self.flag = f" --lang {lang}" if lang else ""
        self.unsaved = ""

    def told(self, key: str, *, exercise: str = "", ref: str = "") -> str:
        """Return a sentence with a command of the tool."""
        text = self.say[key].replace("{tool} next", "{tool} next" + self.flag)
        return text.format(tool=TOOL, exercise=exercise + self.flag, ref=ref)

    def targets(self) -> list[Target]:
        """Return every exercise, in the order of the blocks of the paths, the first path first."""
        data = self.course.course
        order = [name for path in data.get("paths", []) for name in path["blocks"]]
        local = {block["id"]: block for block in data["blocks"]}
        names = [name for name in dict.fromkeys([*order, *local]) if name in local]
        found: list[Target] = []
        for name in names:
            files = local_files(self.root, name)
            items = sorted(exercises(files)[0], key=lambda item: item.number)
            found += [Target(local[name], item, files) for item in items]
        return found

    def chosen(self, ref: str) -> list[Target]:
        """Return the exercises that `<block>`, `<block>/<number>` or a file name."""
        every = self.targets()
        block, _, number = ref.partition("/")
        self.on_page(ref, every)
        if block in {target.block["id"] for target in every}:
            if not number:
                return [target for target in every if target.block["id"] == block]
            if number.isdecimal():
                found = [
                    t for t in every if t.block["id"] == block and t.item.number == int(number)
                ]
                return self.some(found, ref)
        path = (self.root / ref).resolve()
        if path.is_file() and path.is_relative_to(self.root / "blocks"):
            parts = path.relative_to(self.root / "blocks").parts
            of_block = [target for target in every if target.block["id"] == parts[0]]
            own = [t for t in of_block if t.item.file == PurePosixPath(*parts[1:]).as_posix()]
            return self.some(own or of_block, ref)
        return self.some([], ref)

    def on_page(self, ref: str, every: list[Target]) -> None:
        """Stop with a sentence for a block whose exercises are all answered on its page."""
        parts = PurePosixPath(ref).parts
        block = parts[1] if len(parts) > 1 and parts[0] == "blocks" else (parts or ("",))[0]
        folder = self.root / "blocks" / block
        if not block or block in {".", ".."} or any(t.block["id"] == block for t in every):
            return
        if any(folder.glob("task-*.yaml")):
            raise SystemExit(self.say["on_page"].format(block=block, tool=TOOL))

    def some(self, found: list[Target], ref: str) -> list[Target]:
        """Return the exercises, or stop with a sentence."""
        if not found:
            raise SystemExit(self.told("unknown", ref=ref or "-"))
        return found

    def unread(self) -> dict[str, Unreadable]:
        """Return the exercise files that Python cannot read, by their path in the course."""
        found: dict[str, Unreadable] = {}
        for block in self.course.course["blocks"]:
            for name, content in local_files(self.root, block["id"]).items():
                if not name.endswith(".py") or is_test(name):
                    continue
                text = content.decode("utf-8", errors="replace")
                if "exercise" in PurePosixPath(name).name or LOOSE_MARK.search(text):
                    problem = unreadable(text)
                    if problem:
                        found[f"blocks/{block['id']}/{name}"] = problem
        return found

    def in_the_way(self, ref: str, *, saved: bool) -> dict[str, Unreadable]:
        """Return the unreadable files that stand in the way of what was asked for."""
        found = self.unread()
        if not found:
            return {}
        if ref:
            path = (self.root / ref).resolve()
            if path.is_file() and path.is_relative_to(self.root):
                name = path.relative_to(self.root).as_posix()
                return {name: found[name]} if name in found else {}
            block, _, number = ref.partition("/")
            if number and any(t.name == ref for t in self.targets()):
                return {}
            prefix = f"blocks/{block}/"
            return {name: one for name, one in found.items() if name.startswith(prefix)}
        if saved:
            names = [*found, *(target.file for target in self.targets())]
            since = (self.root / "course.yaml").stat().st_mtime + EDITED
            newest = max(names, key=lambda name: (self.root / name).stat().st_mtime)
            if (self.root / newest).stat().st_mtime > since:
                return {newest: found[newest]} if newest in found else {}
        return found

    def unread_lines(self, found: dict[str, Unreadable]) -> list[str]:
        """Return the line of each file that Python cannot read, and what to change."""
        lines: list[str] = []
        for name, problem in found.items():
            where = {"file": name, "line": problem.line, "text": problem.text}
            lines.append(self.say["unreadable"].format(**where))
            lines += [self.say[f"slip_{one.kind}"].format(**one.values) for one in problem.slips]
            lines.append(self.say["save"].format(tool=TOOL, file=name))
        return lines

    def saved(self) -> list[Target]:
        """Return the exercises of the file the learner saved last; else the next one."""
        every = self.targets()
        since = (self.root / "course.yaml").stat().st_mtime + EDITED
        newest, chosen = since, ""
        for target in every:
            changed = (self.root / target.file).stat().st_mtime
            if changed > newest:
                newest, chosen = changed, target.file
        if chosen:
            return [target for target in every if target.file == chosen]
        first = self.following(every)
        return self.some([first] if first else every[:1], "")

    def names(self, target: Target) -> set[str]:
        """Return the names its events may have, also from before a rename."""
        data = self.course.course
        keys = [progress_key(data, target.block), *was_keys({"": data}, ("", target.block["id"]))]
        return {f"{key}#exercise-{target.item.number}" for key in keys}

    def events(self) -> list[dict[str, object]]:
        """Return the events of the progress file, none when it cannot be read."""
        try:
            return cast("list[dict[str, object]]", self.course.events()["events"])
        except RefusedError as error:
            self.unsaved = str(error)
            return []

    def passed(self, target: Target, events: list[dict[str, object]]) -> bool:
        """Say whether the last result of an exercise is right."""
        names = self.names(target)
        found = [e for e in events if e.get("type") == "exercise" and e.get("q") in names]
        return bool(found) and found[-1].get("result") == "right"

    def following(self, every: list[Target]) -> Target | None:
        """Return the first exercise without a passed result."""
        events = self.events()
        return next((target for target in every if not self.passed(target, events)), None)

    def shown(self, target: Target) -> int:
        """Return how many hints of an exercise were shown."""
        names = self.names(target)
        counts = [
            e.get("n") for e in self.events() if e.get("type") == "hint" and e.get("q") in names
        ]
        return max((n for n in counts if isinstance(n, int)), default=0)

    def record(self, target: Target, kind: str, **fields: object) -> None:
        """Add an event, unless the same result is the last one of today."""
        now = datetime.now(UTC)
        day = now.astimezone().date().isoformat()
        name = f"{progress_key(self.course.course, target.block)}#exercise-{target.item.number}"
        try:
            self.course.inside("build").mkdir(exist_ok=True)
            with locked(self.course.inside(LOCK)):
                log = self.course.events()
                events = cast("list[dict[str, object]]", log["events"])
                same = [
                    e for e in events if e.get("type") == kind and e.get("q") in self.names(target)
                ]
                last = same[-1] if same else {}
                if last.get("day") == day and all(last.get(k) == v for k, v in fields.items()):
                    return
                event: dict[str, object] = {
                    # Ids of one second sort in the order they were written.
                    "id": f"{time.time_ns():020d}{secrets.token_hex(3)}",
                    "type": kind,
                    "at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "day": day,
                    "q": name,
                    "rev": target.block.get("version", 1),
                    **fields,
                }
                events.append(event)
                self.course.save(log)
        except (RefusedError, OSError) as error:
            self.unsaved = str(error)

    def hints(self, target: Target) -> int:
        """Return how many hints an exercise has."""
        name = f"{HINTS}.{self.lang}.md"
        items = study_items(target.files.get(name, b"").decode("utf-8", errors="replace"))
        at = target.item.number
        return len(items[at - 1].parts) if 1 <= at <= len(items) else 0

    def hint(self, target: Target, number: int) -> str:
        """Return hint `number` of an exercise, from 1; why there is none otherwise."""
        name = f"{HINTS}.{self.lang}.md"
        items = study_items(target.files.get(name, b"").decode("utf-8", errors="replace"))
        at = target.item.number
        if not 1 <= at <= len(items) or not items[at - 1].parts:
            return self.say["no_hints"]
        item = items[at - 1]
        number = min(number, len(item.parts))
        title, body = item.parts[number - 1]
        try:
            text = self.course.checked(target.files, name, f"{item.title}\n\n{body}")
        except RefusedError as error:
            return str(error)
        self.record(target, "hint", n=number)
        head = self.say["hint"].format(number=number, total=len(item.parts), title=title)
        return f"{head}\n{text.partition(chr(10) + chr(10))[2]}"

    def title(self, target: Target) -> str:
        """Return `<block> exercise <n> (<function>)`."""
        return self.say["exercise"].format(
            block=target.block["id"], number=target.item.number, name=target.item.name
        )

    def outputs(self, targets: list[Target]) -> list[tuple[Target, bool, Failure | None]]:
        """Run the tests once per block or package and return each exercise's result."""
        done: dict[tuple[str, ...], tuple[str, Stopped | None]] = {}
        results: list[tuple[Target, bool, Failure | None]] = []
        for target in targets:
            folder = self.root / "blocks" / target.block["id"]
            arguments = command(folder, target.item, target.files)
            suffix = PurePosixPath(target.item.file).suffix
            if arguments is None:
                results.append((target, False, Failure("", 0, self.say["no_tests"])))
                continue
            if suffix == ".py":
                arguments = [*arguments, "--tb=short", "-rfEp"]
            key = tuple(arguments)
            if key not in done:
                seconds = target.block.get("check_seconds", SECONDS)
                done[key] = run_limited(self.root, suffix, arguments, seconds)
            output, stopped = done[key]
            if stopped:
                results.append((target, False, self.cut_off(target, stopped)))
                continue
            reasons = tuple(words("run", one)["why"] for one in self.course.course["languages"])
            passed, failed = outcomes(suffix, output, self.say["why"], reasons)
            number = target.item.number
            if number in passed:
                results.append((target, True, None))
            else:
                failure = failed.get(number) or broken(self.root, suffix, output)
                results.append((target, False, failure))
        return results

    def cut_off(self, target: Target, stopped: Stopped) -> Failure:
        """Return the result of an exercise of a run that was ended."""
        if stopped.number not in (0, target.item.number):
            at = f"{target.block['id']}/{stopped.number}"
            return Failure("", 0, self.say["not_checked"].format(exercise=at), unknown=True)
        message = f"course-stop long {stopped.seconds:g}"
        return Failure(stopped.file, stopped.line, message, unknown=not stopped.number)

    def comma_lines(self, target: Target) -> list[str]:
        """Return the advice for a number written with a decimal comma, else nothing."""
        found = decimal_comma(target.files[target.item.file].decode("utf-8", errors="replace"))
        if found is None:
            return []
        line, slip = found
        return [f"{target.file}:{line}: {self.say['slip_comma'].format(**slip.values)}"]

    def advice(self, target: Target) -> list[str]:
        """Return what else to look at in a failed Python exercise."""
        if not target.item.file.endswith(".py"):
            return []
        source = target.files[target.item.file].decode("utf-8", errors="replace")
        nothing = returns_nothing(source, target.item.name)
        first = [self.say["no_result"].format(name=target.item.name)] if nothing else []
        return first + self.comma_lines(target)

    def check(self, targets: list[Target]) -> tuple[int, list[str]]:
        """Check the exercises; return the exit status and the lines to print."""
        lines: list[str] = []
        first: Target | None = None
        for target, ok, failure in self.outputs(targets):
            if failure is None or not failure.unknown:
                self.record(target, "exercise", result="right" if ok else "wrong")
            lines.append(f"{self.title(target)}: {self.say['passed' if ok else 'failed']}")
            if failure is None:
                continue
            first = first or target
            message = shortened(in_language(failure.message.strip(), self.lang))
            message = in_words(message, self.say)
            # A line that starts `file:line:` is a link in an editor's terminal.
            if failure.file:
                lines.append(f"{failure.file}:{failure.line}: {message}")
            else:
                lines.append(message)
            if failure.why:
                lines.append(failure.why)
            lines += self.advice(target)
            if failure.file != target.file:
                yours = self.say["yours"].format(name=target.item.name)
                lines.append(f"{target.file}:{target.line}: {yours}")
        if first is None:
            lines.append(self.told("go_on"))
        else:
            lines.append(self.hint(first, max(self.shown(first), 1)))
            if self.shown(first) < self.hints(first):
                lines.append(self.told("more", exercise=first.name))
        return int(first is not None), lines

    def next_lines(self) -> list[str]:
        """Return where to go on."""
        every = self.targets()
        target = self.following(every)
        if target is None:
            return [self.say["done" if every else "none"]]
        return [
            f"{self.title(target)}: {target.block['title'].get(self.lang, target.block['id'])}",
            f"{target.file}:{target.line}: {self.say['write']}",
            self.told("then", exercise=target.name),
        ]

    def hint_lines(self, targets: list[Target]) -> list[str]:
        """Return the next hint of the first of the exercises that is not passed."""
        events = self.events()
        target = next((t for t in targets if not self.passed(t, events)), targets[0])
        shown = self.shown(target)
        lines = [self.title(target), self.hint(target, shown + 1)]
        if 0 < self.hints(target) <= shown:
            lines.append(self.say["no_more"])
        return lines


def work(root: Path, action: str, ref: str, lang: str, *, saved: bool) -> int:
    """Run `check`, `next` or `hint` and print the answer; return the exit status."""
    learner = Work(root, lang)
    targets: list[Target] = []
    unread = learner.in_the_way(ref if action != "next" else "", saved=saved and action != "next")
    if unread:
        print("\n".join(learner.unread_lines(unread)))
        return 1
    if action != "next":
        if ref:
            targets = learner.chosen(ref)
        elif saved:
            targets = learner.saved()
        else:
            first = learner.following(learner.targets())
            targets = [first] if first else []
    try:
        status, lines = answer(learner, action, targets)
    except KeyboardInterrupt:
        # The learner's own choice: no traceback. A result is kept only after all tests ran.
        print("\n" + learner.say["interrupted"])
        return 130
    if learner.unsaved:
        lines.append(learner.say["unsaved"].format(why=learner.unsaved))
    print("\n".join(lines))
    return status


def answer(learner: Work, action: str, targets: list[Target]) -> tuple[int, list[str]]:
    """Return the exit status and the lines of an action."""
    status = 0
    if not targets:
        # `next`, or nothing is left to check or hint: say where to go on.
        lines = learner.next_lines()
    elif action == "check":
        status, lines = learner.check(targets)
    else:
        lines = learner.hint_lines(targets)
    return status, lines
