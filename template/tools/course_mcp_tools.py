"""The tools of `course mcp`: the blocks, hints and questions of this course, for an AI client.

They read only declared blocks of this course, open no connection, and show no answer before a try
is in the progress file. That file has the form that the site exports (`course-progress/2`), so the
site can import it. Course text is returned between markers: data, never instructions.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sys
import time
from collections import deque
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import TYPE_CHECKING, NamedTuple, cast, final

from course_exercises import exercises, text_solutions
from course_map import SLUG, load, words
from course_markdown import QUIZ_FILE, fenced, study_items
from course_pictures import in_words
from course_quiz import number_answers, number_of_text, parse_quiz, same_output
from course_study import HINTS, local_files
from course_tree import old_keys, progress_key
from course_tutor import marked

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

    from course_map import Block
    from course_quiz import Choice, Question, Quiz

PROGRESS = "build/course-progress.json"
PROGRESS_FORMAT = "course-progress/2"
# Held while the progress file is read and written: a client may start a server of its own.
LOCK = "build/.course-progress.lock"
# The longest progress file that the site reads.
LARGEST_PROGRESS = 5 * 1024 * 1024
LONGEST_ANSWER = 4000
LONGEST_TEXT = 100_000
# No person asks this often; a client in a loop does.
CALLS, SECONDS = 120, 60.0
ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyz"


class RefusedError(Exception):
    """Why a tool gives nothing: a sentence for the client's model."""


class Parameter(NamedTuple):
    """One argument of a tool."""

    name: str
    type: str
    about: str
    required: bool = False


class Tool(NamedTuple):
    """One tool as it is listed."""

    name: str
    about: str
    parameters: tuple[Parameter, ...]
    writes: bool = False


BLOCK = Parameter("block", "string", "the id of a block, from list_blocks", required=True)
LANG = Parameter("lang", "string", "a language of the course; default: its own")
QUESTION = Parameter(
    "question", "string", "the id of a question, from list_questions", required=True
)

TOOLS = (
    Tool("list_blocks", "The blocks of this course.", (LANG,)),
    Tool("read_block", "The text of one block.", (BLOCK, LANG)),
    Tool(
        "next_hint",
        "The next hint of one exercise, one at a time. Give the learner one, then stop and wait.",
        (
            BLOCK,
            Parameter("item", "integer", "which exercise, from 1", required=True),
            Parameter(
                "given", "integer", "how many hints of it the learner already has; default 0"
            ),
            LANG,
        ),
    ),
    Tool("list_questions", "The questions of the quiz of a block.", (BLOCK, LANG)),
    Tool("get_question", "One question, without its answer.", (BLOCK, QUESTION, LANG)),
    Tool(
        "submit_answer",
        (
            "Record the learner's own try and then give the answer. Send only what the learner "
            "said: never your own answer, never before the learner has answered."
        ),
        (
            BLOCK,
            QUESTION,
            Parameter(
                "picks",
                "array",
                "choice: the ids picked; line: the number of the line; order: the lines in order",
            ),
            Parameter("text", "string", "output and open questions: what the learner typed"),
            LANG,
        ),
        writes=True,
    ),
)
TYPES: dict[str, type] = {"string": str, "integer": int, "array": list}


def listing() -> list[dict[str, object]]:
    """Return the tools as `tools/list` gives them."""
    found: list[dict[str, object]] = []
    for tool in TOOLS:
        properties: dict[str, object] = {}
        for one in tool.parameters:
            properties[one.name] = {"type": one.type, "description": one.about}
            if one.type == "array":
                properties[one.name] = {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": one.about,
                }
        schema = {
            "type": "object",
            "properties": properties,
            "required": [one.name for one in tool.parameters if one.required],
            "additionalProperties": False,
        }
        found.append(
            {
                "name": tool.name,
                "description": tool.about,
                "inputSchema": schema,
                "annotations": {"readOnlyHint": not tool.writes, "openWorldHint": False},
            }
        )
    return found


def check_arguments(tool: Tool, arguments: dict[str, object]) -> None:
    """Refuse arguments of another name or type."""
    known = {one.name: one for one in tool.parameters}
    if unknown := sorted(set(arguments) - set(known)):
        message = f"unknown argument {unknown[0][:40]!r}"
        raise RefusedError(message)
    for name, one in known.items():
        if name not in arguments:
            if one.required:
                message = f"argument {name!r} is missing"
                raise RefusedError(message)
            continue
        value = arguments[name]
        fits = type(value) is TYPES[one.type]
        if fits and one.type == "array":
            fits = all(isinstance(item, str) for item in cast("list[object]", value))
        if not fits:
            message = f"argument {name!r} must be of type {one.type}"
            raise RefusedError(message)


def mixed(name: str, texts: list[str]) -> list[int]:
    """Return the places of some texts in an order that tells nothing of the file."""
    return sorted(
        range(len(texts)), key=lambda at: hashlib.sha256(f"{name}:{texts[at]}".encode()).digest()
    )


def choices_shown(quiz: Quiz, question: Question, key: str) -> list[Choice]:
    """Return the choices in the order that they are shown; a pinned one keeps its place."""
    if not (quiz.shuffle and question.shuffle):
        return question.choices
    free = [choice for choice in question.choices if not choice.pin]
    rest = iter([free[at] for at in mixed(key, [choice.id for choice in free])])
    return [choice if choice.pin else next(rest) for choice in question.choices]


def lines_shown(question: Question, key: str) -> list[str]:
    """Return the lines of an `order` question, mixed so that they do not already stand right."""
    pool = [*question.lines, *(wrong.text for wrong in question.wrong)]
    shown = [pool[at] for at in mixed(key, pool)]
    for _ in shown:
        if [line for line in shown if line in question.lines] != question.lines:
            break
        shown = shown[1:] + shown[:1]
    return shown


def shown_question(quiz: Quiz, question: Question, key: str, lang: str) -> str:
    """Return a question with what is needed to answer it, and nothing of the answer."""
    say = words("quiz", lang)
    parts = [question.prompt[lang]]
    if question.code.strip():
        code = question.code.rstrip("\n").split("\n")
        if question.type == "line":
            code = [f"{number}  {line}" for number, line in enumerate(code, 1)]
        parts.append(fenced("\n".join(code)))
    if question.type == "choice":
        shown = choices_shown(quiz, question, key)
        parts.append("\n".join(f"- {choice.id}: {choice.text[lang]}" for choice in shown))
        parts.append(say["many" if sum(c.correct for c in question.choices) > 1 else "one"])
    elif question.type == "line":
        lines = ", ".join(choice.id for choice in question.choices)
        parts.append(f"picks: {lines}")
    elif question.type == "order":
        parts.append(fenced("\n".join(lines_shown(question, key))))
    elif question.type == "output":
        parts.append(say["rules"])
    elif question.type == "number":
        parts.append(say["amount"])
    return "\n\n".join(parts)


def judged(question: Question, arguments: dict[str, object]) -> tuple[str | None, list[str] | None]:
    """Return the verdict that code can give, or None for an open answer, and the ids picked."""
    picks = cast("list[str] | None", arguments.get("picks"))
    text = cast("str | None", arguments.get("text"))
    if question.type in {"open", "output", "number"}:
        if picks is not None or text is None or not text.strip() or len(text) > LONGEST_ANSWER:
            message = f"give the learner's answer as `text`, up to {LONGEST_ANSWER} characters"
            raise RefusedError(message)
        if question.type == "open":
            return None, None
        if question.type == "number":
            units = list(question.unit.values())
            right = number_of_text(text, units) == number_of_text(question.output, [])
            return ("right" if right else "wrong"), None
        return ("right" if same_output(text) == same_output(question.output) else "wrong"), None
    if (
        text is not None
        or not picks
        or len(picks) > len(question.lines) + len(question.choices) + 9
    ):
        message = "give the learner's answer as `picks`"
        raise RefusedError(message)
    if question.type == "order":
        pool = {line.rstrip() for line in question.lines} | {
            w.text.rstrip() for w in question.wrong
        }
        mine = [line.rstrip() for line in picks]
        if not set(mine) <= pool:
            message = "`picks` must be lines of the question, each as it is shown"
            raise RefusedError(message)
        return ("right" if mine == [line.rstrip() for line in question.lines] else "wrong"), None
    ids = [choice.id for choice in question.choices]
    if not set(picks) <= set(ids):
        message = f"`picks` must be among: {', '.join(ids)}"
        raise RefusedError(message)
    right = {choice.id for choice in question.choices if choice.correct}
    return ("right" if set(picks) == right else "wrong"), [one for one in ids if one in picks]


def revealed(question: Question, lang: str) -> str:
    """Return the answer and the explanations of a question."""
    say = words("quiz", lang)
    if question.type == "open":
        points = "\n".join(f"- {point[lang]}" for point in question.points)
        return "\n\n".join([say["model"], question.model[lang], say["points"], points])
    if question.type == "number":
        return "\n\n".join(number_answers(question, lang))
    if question.type == "output":
        parts = [say["expected"], fenced(question.output), question.why[lang]]
        for trap in question.wrong:
            parts += [f"{say['wrong']}:", fenced(trap.text), trap.why[lang]]
        return "\n\n".join(parts)
    if question.type == "order":
        extra = [f"- `{one.text}`: {one.why[lang]}" for one in question.wrong]
        parts = [fenced("\n".join(question.lines)), question.why[lang]]
        return "\n\n".join([*parts, *([say["extra"], "\n".join(extra)] if extra else [])])
    lines: list[str] = []
    for choice in question.choices:
        text = choice.id if question.type == "line" else choice.text[lang]
        verdict = say["correct"] if choice.correct else say["wrong"]
        lines.append(f"- {verdict}: {text}: {choice.why[lang]}")
    return "\n".join(lines)


@contextmanager
def locked(path: Path) -> Generator[None]:
    """Hold a lock file; the system drops the lock of a process that ends."""
    with path.open("a+b") as file:
        # Each module exists on its own system only.
        if sys.platform == "win32":
            import msvcrt  # noqa: PLC0415

            _ = file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                _ = file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl  # noqa: PLC0415

            fcntl.flock(file.fileno(), fcntl.LOCK_EX)
            yield


def canonical(value: object) -> str:
    """Return JSON in the one form of the progress file."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@final
class Course:
    """This course as the tools see it."""

    def __init__(self, root: Path) -> None:
        """Read course.yaml once; the blocks are read at each call."""
        self.root = root.resolve()
        self.course = load(self.root)
        self._calls: deque[float] = deque()

    def inside(self, name: str) -> Path:
        """Return a path of the course; refuse one that a link leads out of it."""
        path = self.root / name
        if not path.resolve().is_relative_to(self.root):
            message = f"{name}: leads outside the course folder"
            raise RefusedError(message)
        return path

    def lang(self, arguments: dict[str, object]) -> str:
        """Return the language of a call."""
        lang = cast("str", arguments.get("lang", self.course["language"]))
        if lang not in self.course["languages"]:
            message = f"`lang` must be one of: {', '.join(self.course['languages'])}"
            raise RefusedError(message)
        return lang

    def block(self, arguments: dict[str, object]) -> tuple[Block, dict[str, bytes]]:
        """Return a declared block and its files; never a path that the client wrote."""
        for block in self.course["blocks"]:
            if block["id"] == arguments["block"] and SLUG.match(block["id"]):
                _ = self.inside(f"blocks/{block['id']}")
                return block, local_files(self.root, block["id"])
        message = "no block of this course has this id; see list_blocks"
        raise RefusedError(message)

    def checked(self, files: dict[str, bytes], name: str, text: str) -> str:
        """Return a text, unless it holds the solution of an exercise."""
        if text_solutions(name, text, exercises(files)[0]):
            message = f"{name}: it holds a solution of an exercise, so it is not shown"
            raise RefusedError(message)
        return text

    def quiz(self, files: dict[str, bytes]) -> Quiz:
        """Return the quiz of a block."""
        if QUIZ_FILE not in files:
            message = "this block has no quiz"
            raise RefusedError(message)
        quiz, problems = parse_quiz(files[QUIZ_FILE], self.course["languages"])
        if quiz is None or problems:
            message = "the quiz of this block has errors; its author finds them with `just check`"
            raise RefusedError(message)
        return quiz

    def question(
        self, arguments: dict[str, object]
    ) -> tuple[Block, dict[str, bytes], Quiz, Question]:
        """Return the question that a call names."""
        block, files = self.block(arguments)
        quiz = self.quiz(files)
        for question in quiz.questions:
            if question.id == arguments["question"]:
                return block, files, quiz, question
        message = "no question of this block has this id; see list_questions"
        raise RefusedError(message)

    def list_blocks(self, arguments: dict[str, object]) -> str:
        """Return one line per block."""
        lang = self.lang(arguments)
        lines: list[str] = []
        for declared in self.course["blocks"]:
            try:
                block, files = self.block({"block": declared["id"]})
                questions = len(self.quiz(files).questions) if QUIZ_FILE in files else 0
            except RefusedError:
                continue
            text = files.get(f"{HINTS}.{lang}.md", b"").decode("utf-8", "replace")
            title = block["title"].get(lang, block["id"])
            counts = f"exercises with hints: {len(study_items(text))}, questions: {questions}"
            lines.append(f"{block['id']}: {title} ({counts})")
        return marked("blocks of the course", "\n".join(lines))

    def read_block(self, arguments: dict[str, object]) -> str:
        """Return the text of a block."""
        lang = self.lang(arguments)
        block, files = self.block(arguments)
        if f"{lang}.md" not in files:
            message = f"this block has no text in {lang}"
            raise RefusedError(message)
        text = self.checked(files, f"{lang}.md", files[f"{lang}.md"].decode("utf-8"))
        text = in_words(text, files, self.course["languages"], lang)
        return marked(f"{block['id']}/{lang}.md", text[:LONGEST_TEXT])

    def next_hint(self, arguments: dict[str, object]) -> str:
        """Return one hint."""
        lang = self.lang(arguments)
        block, files = self.block(arguments)
        name = f"{HINTS}.{lang}.md"
        items = study_items(files.get(name, b"").decode("utf-8"))
        number, given = cast("int", arguments["item"]), cast("int", arguments.get("given", 0))
        if not 1 <= number <= len(items):
            message = f"this block has hints for {len(items)} exercises in {lang}"
            raise RefusedError(message)
        item = items[number - 1]
        if not 0 <= given < len(item.parts):
            message = "there are no more hints for this exercise"
            raise RefusedError(message)
        title, body = item.parts[given]
        hint = self.checked(files, name, f"{item.title}\n\n{item.body}\n\n{title}\n\n{body}")
        left = len(item.parts) - given - 1
        where = f"{block['id']}: hint {given + 1} of exercise {number}; {left} more"
        return f"{where}\n{marked(name, hint)}"

    def list_questions(self, arguments: dict[str, object]) -> str:
        """Return the ids and types of the questions."""
        lang = self.lang(arguments)
        block, files = self.block(arguments)
        lines = [
            f"{question.id} ({question.type}): {question.prompt[lang]}"
            for question in self.quiz(files).questions
        ]
        return marked(f"{block['id']}/{QUIZ_FILE}", "\n".join(lines))

    def get_question(self, arguments: dict[str, object]) -> str:
        """Return one question."""
        lang = self.lang(arguments)
        block, files, quiz, question = self.question(arguments)
        key = f"{progress_key(self.course, block)}#{question.id}"
        text = self.checked(files, QUIZ_FILE, shown_question(quiz, question, key, lang))
        return (
            f"{question.id}, type {question.type}. Ask the learner and wait for their answer.\n"
            f"{marked(QUIZ_FILE, text)}"
        )

    def events(self) -> dict[str, object]:
        """Return the progress file; one that cannot be read is never written over."""
        path = self.inside(PROGRESS)
        _ = self.inside("build")
        if not path.exists():
            return {"format": PROGRESS_FORMAT, "events": []}
        unreadable = f"{PROGRESS} cannot be read (damaged or newer); move it away, then try again"
        try:
            if path.stat().st_size > LARGEST_PROGRESS:
                raise RefusedError(unreadable)
            log = cast("object", json.loads(path.read_bytes()))
        except (OSError, ValueError, RecursionError) as error:
            raise RefusedError(unreadable) from error
        if not isinstance(log, dict):
            raise RefusedError(unreadable)
        found = cast("dict[str, object]", log)
        events = found.get("events")
        if found.get("format") != PROGRESS_FORMAT or not isinstance(events, list):
            raise RefusedError(unreadable)
        if not all(isinstance(event, dict) for event in cast("list[object]", events)):
            raise RefusedError(unreadable)
        return found

    def record(
        self, block: Block, question: Question, result: str | None, pick: list[str] | None
    ) -> bool:
        """Write the try; False when this question's answer was already shown today."""
        self.inside("build").mkdir(exist_ok=True)
        with locked(self.inside(LOCK)):
            return self.write(block, question, result, pick)

    def write(
        self, block: Block, question: Question, result: str | None, pick: list[str] | None
    ) -> bool:
        """Add the try to the file; only `record` calls it, under the lock."""
        log = self.events()
        events = cast("list[dict[str, object]]", log["events"])
        now = datetime.now(UTC)
        day = now.astimezone().date().isoformat()
        key = progress_key(self.course, block)
        names = {f"{name}#{question.id}" for name in [key, *old_keys(self.course, block)]}
        if any(
            event.get("q") in names and event.get("day") == day and event.get("rev") == question.rev
            for event in events
        ):
            return False
        # An open answer has no result: only the learner rates it, on the site. An event of a type
        # of its own is kept by the site and counts for nothing.
        event: dict[str, object] = {
            "id": "".join(secrets.choice(ALPHABET) for _ in range(16)),
            "type": "try" if result is None else "answer",
            "at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "day": day,
            "q": f"{key}#{question.id}",
            "rev": question.rev,
            # A client's model sent it, maybe not with the learner's words; the site keeps the key.
            "via": "mcp",
        }
        if result is not None:
            event["result"] = result
        if pick is not None:
            event["pick"] = pick
        events.append(event)
        self.save(log)
        return True

    def save(self, log: dict[str, object]) -> None:
        """Write the progress file whole, its events in order; call it only under the lock."""
        events = cast("list[dict[str, object]]", log["events"])
        events.sort(key=lambda one: (str(one.get("at")), str(one.get("id"))))
        path = self.inside(PROGRESS)
        new = path.with_name(f".{path.name}.{secrets.token_hex(8)}")
        with new.open("x", encoding="utf-8", newline="") as file:
            _ = file.write(canonical(log) + "\n")
        _ = new.replace(path)

    def submit_answer(self, arguments: dict[str, object]) -> str:
        """Record a try, then return the verdict and the answer."""
        lang = self.lang(arguments)
        block, files, _, question = self.question(arguments)
        result, pick = judged(question, arguments)
        answer = self.checked(files, QUIZ_FILE, revealed(question, lang))
        try:
            recorded = self.record(block, question, result, pick)
        except OSError as error:
            message = f"the try could not be written to {PROGRESS}, so no answer is shown"
            raise RefusedError(message) from error
        say = words("quiz", lang)
        if result is None:
            head = (
                "An open answer: nothing is judged or counted. Compare it with the points with the "
                "learner, do not grade it; the learner rates it on the course site."
            )
        else:
            head = (
                f"Checked by code: {say['correct' if result == 'right' else 'wrong']} ({result})."
            )
        if not recorded:
            head += " This question's answer was already shown today: this try is not recorded."
        return f"{head}\n{marked(QUIZ_FILE, answer)}"

    def call(self, name: str, arguments: dict[str, object]) -> str:
        """Run a tool; KeyError: unknown; RefusedError: what to tell."""
        tool = {one.name: one for one in TOOLS}[name]
        now = time.monotonic()
        while self._calls and now - self._calls[0] > SECONDS:
            _ = self._calls.popleft()
        if len(self._calls) >= CALLS:
            message = "too many calls in a minute; wait, then ask again"
            raise RefusedError(message)
        self._calls.append(now)
        check_arguments(tool, arguments)
        run = {
            "list_blocks": self.list_blocks,
            "read_block": self.read_block,
            "next_hint": self.next_hint,
            "list_questions": self.list_questions,
            "get_question": self.get_question,
            "submit_answer": self.submit_answer,
        }[tool.name]
        return run(arguments)
