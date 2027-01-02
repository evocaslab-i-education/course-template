"""`blocks/<id>/quiz.yaml` (format `quiz/1`): the refusals of `check`, the page list, the converter.

The page holds every question, answer and explanation in the author's order, the answers in a closed
`<details>`: that is the page without a script. `course_quiz.js` turns the same list into a form;
the types `output`, `number`, `order` and `open` need `course_kinds.js` as well.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import unicodedata
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, NamedTuple, cast

import yaml
from course_map import SLUG, words
from course_markdown import FENCE, QUIZ_FILE, fenced, headings, study_items
from course_number import bare, readings, split

if TYPE_CHECKING:
    from collections.abc import Callable

FORMAT = "quiz/1"
KINDS = ("recall", "apply", "predict")
FILE_KEYS = {"format", "shuffle", "questions"}
QUESTION_KEYS = {"id", "rev", "section", "kind", "type", "prompt", "code", "shuffle"}
# The other keys of a question, by its type.
TYPE_KEYS = {
    "choice": {"choices"},
    "output": {"answer", "why", "traps"},
    "number": {"answer", "why", "traps", "unit", "tolerance"},
    "line": {"choices"},
    "order": {"lines", "extra", "why"},
    "open": {"answer", "points"},
}
# The types that `course_kinds.js` shows.
RARER = {"output", "order", "open", "number"}
CHOICE_KEYS = {"id", "correct", "pin", "text", "why"}
LINE_KEYS = {"line", "correct", "why"}
FEWEST_CHOICES = 2
FEWEST_LINES_TO_PICK = 3
FEWEST_LINES_TO_ORDER = 2
POINTS = range(2, 6)
# A draft leaves this where a person has to write.
GAP = "TODO"
# How many questions of an earlier block warm up a later one.
WARM_QUESTIONS = 3
# A right choice this much longer than every wrong one gives itself away.
CLEARLY_LONGER = 1.3
# `quiz_length` in course.yaml. The share of right choices that are strictly longest (or shortest)
# has to stay under the limit, in percent; `fail` turns a warning into an error.
LENGTH_KEYS = {"limit", "fail"}
LENGTH_LIMIT = 50
# With fewer counted questions the shares are only shown.
FEWEST_COUNTED = 20
# How many questions a message about the length names, the largest difference first.
NAMED_QUESTIONS = 10
LANGUAGE = re.compile(r"[a-z]{2}")
# The files of a block that are code.
CODE_FILES = {".py", ".rs", ".sh", ".ps1", ".sql"}


class Choice(NamedTuple):
    """One answer to pick."""

    id: str
    correct: bool
    # It keeps its place when the others are shuffled.
    pin: bool
    text: dict[str, str]
    why: dict[str, str]


class Wrong(NamedTuple):
    """A wrong output, or a line that does not belong, and why."""

    text: str
    why: dict[str, str]


class Question(NamedTuple):
    """One question; the fields after `choices` belong to single types."""

    id: str
    rev: int
    # The number of the `##` part of the block text that it asks about.
    section: int | None
    prompt: dict[str, str]
    code: str
    shuffle: bool
    # `choice` and `line`; the id of a line is its number.
    choices: list[Choice]
    type: str
    # `output`: what the code prints. `open`: the model answer, per language.
    output: str
    model: dict[str, str]
    why: dict[str, str]
    # The known wrong outputs of `output`, the lines that do not belong of `order`.
    wrong: list[Wrong]
    lines: list[str]
    points: list[dict[str, str]]
    # `number`: the accepted spellings of the unit, the one shown in each language, and how far a
    # typed number may be from the answer.
    unit: tuple[str, ...] = ()
    unit_shown: dict[str, str] | None = None
    tolerance: float = 0


class Quiz(NamedTuple):
    """A quiz file without problems."""

    shuffle: bool
    questions: list[Question]


def repeated(names: list[str]) -> list[str]:
    """Return the names that stand more than once."""
    return sorted({name for name in names if name and names.count(name) > 1})


def twice_keys(root: yaml.Node | None) -> list[str]:
    """Return the keys that stand twice in one mapping: the second would win without a word."""
    found: list[str] = []
    todo: list[object] = [root]
    seen: set[int] = set()
    while todo:
        node = todo.pop()
        # An alias may lead back to a node: each one is read once.
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, yaml.MappingNode):
            pairs = cast("list[tuple[object, object]]", node.value)
            keys = [key for key, _ in pairs if isinstance(key, yaml.ScalarNode)]
            found += repeated([str(cast("object", key.value)) for key in keys])
            todo += [value for _, value in pairs]
        elif isinstance(node, yaml.SequenceNode):
            todo += cast("list[object]", node.value)
    return found


def name_of(value: object) -> str | None:
    """Return the `id` of a mapping, to name it in a problem."""
    values = cast("dict[object, object]", value) if isinstance(value, dict) else {}
    name = values.get("id")
    return name if isinstance(name, str) else None


def entry(value: object, where: str, known: set[str], problems: list[str]) -> dict[str, object]:
    """Return a mapping and name its unknown keys; an empty one for another value."""
    if not isinstance(value, dict):
        problems.append(f"{where}: not a mapping")
        return {}
    found = cast("dict[object, object]", value)
    problems += [f"{where}: unknown key {key}" for key in found if key not in known]
    return {str(key): item for key, item in found.items()}


def texts(
    values: dict[str, object], key: str, where: str, languages: list[str], problems: list[str]
) -> dict[str, str]:
    """Return a text per language and name the languages of the course that are missing."""
    value = values.get(key)
    found = cast("dict[object, object]", value) if isinstance(value, dict) else {}
    result: dict[str, str] = {}
    for lang, text in found.items():
        if not (isinstance(lang, str) and LANGUAGE.fullmatch(lang)):
            problems.append(f"{where}: {key}.{lang} is not a language code")
        elif not (isinstance(text, str) and text.strip()):
            problems.append(f"{where}: {key}.{lang} is not a text")
        elif text.lstrip().startswith(GAP):
            problems.append(f"{where}: {key}.{lang} is still a gap ({GAP})")
            result[lang] = text
        else:
            result[lang] = text
    problems += [f"{where}: no {key}.{lang}" for lang in languages if lang not in result]
    return result


def flag(
    values: dict[str, object], key: str, where: str, problems: list[str], *, default: bool
) -> bool:
    """Return a true or false value."""
    value = values.get(key, default)
    if not isinstance(value, bool):
        problems.append(f"{where}: {key} is true or false")
        return default
    return value


def number(value: object) -> bool:
    """Say whether a value is a whole number from 1; `true` is not one."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def identifier(values: dict[str, object], where: str, problems: list[str]) -> str:
    """Return the id of a question or a choice: it stands in the learner's log."""
    name = values.get("id")
    if isinstance(name, str) and SLUG.fullmatch(name):
        return name
    problems.append(f"{where}: the id is not a lower-case slug: {name!r}")
    return ""


def parse_choice(value: object, where: str, languages: list[str], problems: list[str]) -> Choice:
    """Read one choice."""
    name = name_of(value)
    where = f"{where}: {name}" if name is not None else where
    values = entry(value, where, CHOICE_KEYS, problems)
    return Choice(
        identifier(values, where, problems),
        flag(values, "correct", where, problems, default=False),
        flag(values, "pin", where, problems, default=False),
        texts(values, "text", where, languages, problems),
        texts(values, "why", where, languages, problems),
    )


def same_output(text: str) -> str:
    """Return an output as the page compares it (`same` in course_kinds.js)."""
    text = unicodedata.normalize("NFC", text).replace("\u00a0", " ")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(line.rstrip(" \t") for line in lines).rstrip("\n")


def number_of_text(text: str, units: list[str]) -> float | None:
    """Return a typed number as the page reads it (`value` in course_kinds.js), else None."""
    value, unit = split(text)
    if value is None or (unit and bare(unit) not in map(bare, units)):
        return None
    return value


def right_number(question: Question, text: str) -> bool:
    """Say whether a typed text means the answer of a `number` question."""
    wanted = number_of_text(question.output, [])
    if wanted is None or number_of_text(text, list(question.unit)) is None:
        return False
    return any(abs(read - wanted) <= question.tolerance + 1e-9 for read in readings(text))


def plain(value: object, where: str, problems: list[str]) -> str:
    """Return a text that is the same in every language: code or output."""
    if not (isinstance(value, str) and value.strip()):
        problems.append(f"{where}: not a text")
        return ""
    return value


def listed(value: object) -> list[object]:
    """Return a list, or an empty one for another value."""
    return cast("list[object]", value) if isinstance(value, list) else []


def parse_line(
    value: object, where: str, code: list[str], languages: list[str], problems: list[str]
) -> Choice:
    """Read one candidate line of a `line` question."""
    values = entry(value, where, LINE_KEYS, problems)
    line = values.get("line")
    if not number(line) or cast("int", line) > len(code):
        problems.append(f"{where}: the code has no line {line}")
    else:
        where = f"{where.rpartition(': ')[0]}: {line}"
    return Choice(
        str(line),
        flag(values, "correct", where, problems, default=False),
        pin=True,
        text={},
        why=texts(values, "why", where, languages, problems),
    )


def parse_wrong(
    value: object, key: str, where: str, languages: list[str], problems: list[str]
) -> Wrong:
    """Read a wrong output (`answer`) or a line that does not belong (`text`)."""
    values = entry(value, where, {key, "why"}, problems)
    text = plain(values.get(key), f"{where}: {key}", problems)
    return Wrong(text, texts(values, "why", where, languages, problems))


def parse_choices(
    values: dict[str, object], where: str, languages: list[str], problems: list[str]
) -> list[Choice]:
    """Read the choices of a `choice` question."""
    choices = [
        parse_choice(item, where, languages, problems) for item in listed(values.get("choices"))
    ]
    if len(choices) < FEWEST_CHOICES:
        problems.append(f"{where}: fewer than {FEWEST_CHOICES} choices")
    elif not any(choice.correct for choice in choices):
        problems.append(f"{where}: no correct choice")
    return choices


def parse_picked_line(
    question: Question,
    values: dict[str, object],
    where: str,
    languages: list[str],
    problems: list[str],
) -> Question:
    """Read the lines of a `line` question."""
    code = question.code.rstrip("\n").split("\n")
    choices = [
        parse_line(item, f"{where}: line", code, languages, problems)
        for item in listed(values.get("choices"))
    ]
    if len(choices) < FEWEST_LINES_TO_PICK:
        problems.append(f"{where}: fewer than {FEWEST_LINES_TO_PICK} lines to pick from")
    if sum(choice.correct for choice in choices) != 1:
        problems.append(f"{where}: one line is correct, not more or fewer")
    ordered = sorted(choices, key=lambda choice: int(choice.id) if choice.id.isdigit() else 0)
    return question._replace(choices=ordered, shuffle=False)


def optional(values: dict[str, object], key: str, where: str, problems: list[str]) -> list[object]:
    """Return a list that may be left out; another value would be dropped without a word."""
    if key in values and not isinstance(values[key], list):
        problems.append(f"{where}: {key} is not a list")
    return listed(values.get(key))


def parse_output(
    question: Question,
    values: dict[str, object],
    where: str,
    languages: list[str],
    problems: list[str],
) -> Question:
    """Read the answer and the traps of an `output` question."""
    output = values.get("answer")
    if not (isinstance(output, str) and output.strip()):
        problems.append(f"{where}: no answer")
        output = ""
    traps = [
        parse_wrong(item, "answer", f"{where}: trap {at}", languages, problems)
        for at, item in enumerate(optional(values, "traps", where, problems), 1)
    ]
    problems += [
        f"{where}: trap {at}: the same as the answer"
        for at, trap in enumerate(traps, 1)
        if same_output(trap.text) == same_output(output)
    ]
    # The Tab key leaves the field of the learner, so such an output could not be typed.
    if "\t" in output:
        problems.append(f"{where}: the answer has a tab")
    problems += [
        f"{where}: trap {at}: the answer has a tab"
        for at, trap in enumerate(traps, 1)
        if "\t" in trap.text
    ]
    why = texts(values, "why", where, languages, problems)
    return question._replace(output=output, wrong=traps, why=why)


def as_number(value: object, where: str, problems: list[str]) -> str:
    """Return the number of an answer or a trap as text, without a unit."""
    text = str(value).strip() if type(value) in {int, float, str} else ""
    if number_of_text(text, []) is None:
        problems.append(f"{where}: not a number; the answer is a number, its unit stands in `unit`")
    return text


def parse_number(
    question: Question,
    values: dict[str, object],
    where: str,
    languages: list[str],
    problems: list[str],
) -> Question:
    """Read the answer, the unit, the tolerance and the traps of a `number` question."""
    if question.code:
        problems.append(f"{where}: a number question has no code")
    answer = as_number(values.get("answer"), f"{where}: answer", problems)
    # One spelling for all languages, a list of accepted spellings, or the unit of each language.
    given = values.get("unit")
    shown: dict[str, str] = {}
    if isinstance(given, str):
        spellings = [given.strip()]
    elif isinstance(given, list):
        spellings = [str(item).strip() for item in cast("list[object]", given)]
    elif given is not None:
        shown = texts(values, "unit", where, languages, problems)
        spellings = list(shown.values())
    else:
        spellings = []
    if spellings and not shown:
        shown = dict.fromkeys(languages, spellings[0])
    if any("|" in one for one in spellings):
        problems.append(f"{where}: unit has a `|`")
    tolerance = values.get("tolerance", 0)
    if not isinstance(tolerance, int | float) or tolerance < 0:
        problems.append(f"{where}: tolerance is a number, 0 or more")
        tolerance = 0
    wrong: list[Wrong] = []
    for at, item in enumerate(optional(values, "traps", where, problems), 1):
        place = f"{where}: trap {at}"
        trap = entry(item, place, {"answer", "why"}, problems)
        text = as_number(trap.get("answer"), f"{place}: answer", problems)
        wrong.append(Wrong(text, texts(trap, "why", place, languages, problems)))
        same = number_of_text(text, [])
        if same is not None and same == number_of_text(answer, []):
            problems.append(f"{place}: the same as the answer")
    why = texts(values, "why", where, languages, problems)
    return question._replace(
        output=answer,
        unit=tuple(dict.fromkeys(spellings)),
        unit_shown=shown,
        tolerance=tolerance,
        wrong=wrong,
        why=why,
    )


def parse_order(
    question: Question,
    values: dict[str, object],
    where: str,
    languages: list[str],
    problems: list[str],
) -> Question:
    """Read the lines of an `order` question."""
    lines = [
        plain(item, f"{where}: line {at}", problems)
        for at, item in enumerate(listed(values.get("lines")), 1)
    ]
    if len(lines) < FEWEST_LINES_TO_ORDER:
        problems.append(f"{where}: fewer than {FEWEST_LINES_TO_ORDER} lines")
    extra = [
        parse_wrong(item, "text", f"{where}: extra {at}", languages, problems)
        for at, item in enumerate(optional(values, "extra", where, problems), 1)
    ]
    problems += [
        f"{where}: extra {at}: also a line of the answer"
        for at, one in enumerate(extra, 1)
        if one.text.rstrip() in {line.rstrip() for line in lines}
    ]
    why = texts(values, "why", where, languages, problems)
    return question._replace(lines=lines, wrong=extra, why=why)


def parse_open(
    question: Question,
    values: dict[str, object],
    where: str,
    languages: list[str],
    problems: list[str],
) -> Question:
    """Read the model answer and the points of an `open` question."""
    points = [
        texts({"point": item}, "point", f"{where}: point {at}", languages, problems)
        for at, item in enumerate(listed(values.get("points")), 1)
    ]
    if len(points) not in POINTS:
        problems.append(f"{where}: {POINTS.start} to {POINTS.stop - 1} points")
    model = texts(values, "answer", where, languages, problems)
    return question._replace(model=model, points=points)


def parse_typed(
    question: Question,
    values: dict[str, object],
    where: str,
    languages: list[str],
    problems: list[str],
) -> Question:
    """Read what only the type of a question has."""
    if question.type in {"output", "line"} and not question.code.strip():
        problems.append(f"{where}: no code")
    if question.type == "choice":
        return question._replace(choices=parse_choices(values, where, languages, problems))
    readers = {
        "line": parse_picked_line,
        "output": parse_output,
        "number": parse_number,
        "order": parse_order,
        "open": parse_open,
    }
    return readers[question.type](question, values, where, languages, problems)


def type_of(value: object) -> object:
    """Return the type a question says it has."""
    given = cast("dict[object, object]", value) if isinstance(value, dict) else {}
    return given.get("type", "choice")


def parse_question(
    value: object, place: str, languages: list[str], problems: list[str]
) -> Question:
    """Read one question."""
    name = name_of(value)
    where = name if name is not None else place
    form = type_of(value)
    if not isinstance(form, str) or form not in TYPE_KEYS:
        problems.append(f"{where}: unknown type {form}")
        form = "choice"
    values = entry(value, where, QUESTION_KEYS | TYPE_KEYS[form], problems)
    kind = values.get("kind", KINDS[0])
    if kind not in KINDS:
        problems.append(f"{where}: unknown kind {kind}")
    rev = values.get("rev", 1)
    if not number(rev):
        problems.append(f"{where}: rev is a number, 1 or more")
    section = values.get("section")
    if section is not None and not number(section):
        problems.append(f"{where}: section is a number, 1 or more")
    code = values.get("code", "")
    if not isinstance(code, str):
        problems.append(f"{where}: code is a text")
    question = Question(
        identifier(values, where, problems),
        cast("int", rev),
        cast("int | None", section),
        texts(values, "prompt", where, languages, problems),
        code if isinstance(code, str) else "",
        flag(values, "shuffle", where, problems, default=True),
        [],
        form,
        output="",
        model={},
        why={},
        wrong=[],
        lines=[],
        points=[],
    )
    question = parse_typed(question, values, where, languages, problems)
    problems += [
        f"{where}: two choices have the id {twice}"
        for twice in repeated([choice.id for choice in question.choices])
    ]
    return question


def parse_quiz(content: bytes, languages: list[str]) -> tuple[Quiz | None, list[str]]:
    """Read a quiz file; return it, or None with what is wrong in it."""
    try:
        document = content.decode("utf-8")
        loaded = cast("object", yaml.safe_load(document))
        twice = twice_keys(yaml.compose(document, yaml.SafeLoader))
    # ValueError: also what a value such as the date 2026-02-30 raises, and text that is not UTF-8.
    except (ValueError, yaml.YAMLError, RecursionError) as error:
        return None, [f"not YAML: {' '.join(str(error).split())}"]
    problems = [f"{key} stands twice" for key in twice]
    values = entry(loaded, "file", FILE_KEYS, problems)
    if values.get("format") != FORMAT:
        return None, [f"expected `format: {FORMAT}`, got {values.get('format')!r}"]
    items = values.get("questions")
    listed = cast("list[object]", items) if isinstance(items, list) else []
    if not listed:
        problems.append("no questions")
    questions = [
        parse_question(item, f"question {at}", languages, problems)
        for at, item in enumerate(listed, 1)
    ]
    problems += [
        f"two questions have the id {twice}"
        for twice in repeated([question.id for question in questions])
    ]
    shuffle = flag(values, "shuffle", "file", problems, default=True)
    return (None if problems else Quiz(shuffle, questions)), problems


def part_count(text: bytes) -> int:
    """Return the number of `##` parts of a block text."""
    return sum(level == len("##") for level, _, _ in headings(text.decode("utf-8")))


def longest_is_right(question: Question, lang: str) -> bool:
    """Say whether the length of a choice alone shows the right one."""
    right = [len(one.text[lang]) for one in question.choices if one.correct]
    wrong = [len(one.text[lang]) for one in question.choices if not one.correct]
    return bool(right and wrong) and max(right) > CLEARLY_LONGER * max(wrong)


class LengthCheck(NamedTuple):
    """What the lengths of the choices of a whole course give away."""

    errors: list[str]
    warnings: list[str]
    # The two shares of each language, over or under the limit.
    shares: list[str]


class Lengths(NamedTuple):
    """The counted questions of one language."""

    counted: int
    # By how many characters the right choice is longer (shorter) than every wrong one, and where.
    longest: list[tuple[int, str]]
    shortest: list[tuple[int, str]]


def length_setting(value: object) -> tuple[int, bool, list[str]]:
    """Return the limit, whether to fail and what is wrong, from `quiz_length` of course.yaml."""
    given: object = {} if value is None else value
    values = cast("dict[str, object]", given) if isinstance(given, dict) else {}
    limit, fail = values.get("limit", LENGTH_LIMIT), values.get("fail", False)
    if (
        isinstance(given, dict)
        and values.keys() <= LENGTH_KEYS
        and isinstance(limit, int)
        and not isinstance(limit, bool)
        and 1 <= limit <= 100  # noqa: PLR2004
        and isinstance(fail, bool)
    ):
        return limit, fail, []
    hint = "it holds `limit` (a number from 1 to 100) and `fail` (true or false)"
    return LENGTH_LIMIT, False, [f"course.yaml: quiz_length: {hint}"]


def choice_lengths(quizzes: list[tuple[str, Quiz]], lang: str) -> Lengths:
    """Count the questions with exactly one right choice and a text in every choice."""
    counted = 0
    longest: list[tuple[int, str]] = []
    shortest: list[tuple[int, str]] = []
    for name, quiz in quizzes:
        for question in quiz.questions:
            sizes = [(len(one.text.get(lang, "").strip()), one.correct) for one in question.choices]
            right = [size for size, correct in sizes if correct]
            wrong = [size for size, correct in sizes if not correct]
            every_text = all(size for size, _ in sizes)
            if question.type != "choice" or len(right) != 1 or not wrong or not every_text:
                continue
            counted += 1
            where = f"{name}/{question.id}"
            if right[0] > max(wrong):
                longest.append((right[0] - max(wrong), where))
            if right[0] < min(wrong):
                shortest.append((min(wrong) - right[0], where))
    return Lengths(counted, longest, shortest)


def worst(found: list[tuple[int, str]]) -> str:
    """Name the questions with the largest difference of length first."""
    ordered = sorted(found, key=lambda one: (-one[0], one[1]))
    named = ", ".join(f"{where} ({by})" for by, where in ordered[:NAMED_QUESTIONS])
    rest = len(ordered) - NAMED_QUESTIONS
    return f"{named} and {rest} more" if rest > 0 else named


def length_check(
    files: list[tuple[str, dict[str, bytes]]], languages: list[str], setting: object
) -> LengthCheck:
    """Check over all quizzes of a course that length does not show the right choice."""
    limit, fail, errors = length_setting(setting)
    warnings: list[str] = []
    shares: list[str] = []
    read = [
        (name, parse_quiz(of[QUIZ_FILE], languages)[0]) for name, of in files if QUIZ_FILE in of
    ]
    # A broken file has its problems already.
    quizzes = [(name, quiz) for name, quiz in read if quiz is not None]
    for lang in languages:
        counted, longest, shortest = choice_lengths(quizzes, lang)
        if not counted:
            continue
        # Whole percents, rounded down: what is shown is at the limit only when the share is.
        percent = [len(found) * 100 // counted for found in (longest, shortest)]
        few = counted < FEWEST_COUNTED
        note = f" (under {FEWEST_COUNTED}: report only)" if few else ""
        line = (
            f"quiz lengths: {lang}: the right choice is strictly longest in {percent[0]} %"
            f" and strictly shortest in {percent[1]} % of {counted} questions{note}"
        )
        shares.append(line)
        if few:
            continue
        kinds = ("longest", "shortest")
        for kind, found, share in zip(kinds, (longest, shortest), percent, strict=True):
            if share >= limit:
                message = (
                    f"quiz lengths: {lang}: the right choice is strictly {kind} in {len(found)}"
                    f" of {counted} questions ({share} %, it has to be under {limit} %). Give the"
                    " choices of a question similar length and detail, never pad the right one."
                    f" Largest difference in characters first: {worst(found)}"
                )
                (errors if fail else warnings).append(message)
    return LengthCheck(errors, warnings, shares)


def holds_code(files: dict[str, bytes], languages: list[str]) -> bool:
    """Say whether a block has a code file, or a fenced code block in its text."""
    if any(PurePosixPath(name).suffix in CODE_FILES for name in files):
        return True
    return any(
        FENCE.match(line)
        for lang in languages
        for line in files.get(f"{lang}.md", b"").decode("utf-8", errors="replace").split("\n")
    )


def quiz_warnings(name: str, files: dict[str, bytes], languages: list[str]) -> list[str]:
    """Return the hints that the quiz of a block gives away; a broken file has only its problems."""
    if QUIZ_FILE not in files:
        return []
    quiz, _ = parse_quiz(files[QUIZ_FILE], languages)
    asked = [] if quiz is None else [one for one in quiz.questions if one.type == "choice"]
    warnings: list[str] = []
    read = quiz is not None and any(one.type in {"output", "line"} for one in quiz.questions)
    if quiz is not None and not read and holds_code(files, languages):
        hint = "the block has code, but no question of type `output` or `line`"
        warnings.append(f"{name}/{QUIZ_FILE}: {hint}")
    for lang in languages:
        count = sum(longest_is_right(question, lang) for question in asked)
        if count * 2 > len(asked):
            where = f"{name}/{QUIZ_FILE}: {lang}"
            hint = "the right choice is clearly the longest"
            warnings.append(f"{where}: {hint} in {count} of {len(asked)} choice questions")
    return warnings


def quiz_problems(name: str, files: dict[str, bytes], languages: list[str]) -> list[str]:
    """Return what is wrong in the quiz of a block, if it has one."""
    if QUIZ_FILE not in files:
        return []
    where = f"{name}/{QUIZ_FILE}"
    quiz, problems = parse_quiz(files[QUIZ_FILE], languages)
    problems = [f"{where}: {problem}" for problem in problems]
    if quiz is None:
        return problems
    parts = {lang: part_count(files[f"{lang}.md"]) for lang in languages if f"{lang}.md" in files}
    if len(set(parts.values())) > 1:
        counts = ", ".join(f"{lang} {count}" for lang, count in parts.items())
        problems.append(f"{where}: the texts have different numbers of `##` parts: {counts}")
    most = min(parts.values(), default=0)
    problems += [
        f"{where}: {question.id}: section {question.section} does not exist"
        for question in quiz.questions
        if question.section is not None and question.section > most
    ]
    return problems


class Renderers(NamedTuple):
    """How a text of the quiz becomes HTML: one line, or several paragraphs."""

    line: Callable[[str], str]
    text: Callable[[str], str]


def shown_code(code: str, lang: str = "") -> str:
    """Return code as a block that the keyboard can scroll."""
    mark = f' lang="{lang}"' if lang else ""
    return f'<pre tabindex="0"{mark}><code>{html.escape(code)}</code></pre>' if code else ""


def one_line(code: str) -> str:
    """Return one line of code that keeps its spaces."""
    return f"<code>{html.escape(code)}</code>"


def choice_parts(question: Question, lang: str, render: Renderers) -> tuple[str, str]:
    """Return the choices of a question and its answers."""
    say = words("quiz", lang)
    code = question.code.rstrip("\n").split("\n")
    choices: list[str] = []
    answers: list[str] = []
    for choice in question.choices:
        if question.type == "line":
            number_of = int(choice.id)
            text = f"{say['line'].format(number=number_of)} {one_line(code[number_of - 1])}"
        else:
            text = render.line(choice.text[lang])
        pin = " data-pin" if choice.pin else ""
        choices.append(f'<li data-id="{choice.id}"{pin}>{text}</li>')
        verdict = say["correct"] if choice.correct else say["wrong"]
        mark = " data-correct" if choice.correct else ""
        told = f"<p><strong>{verdict}:</strong> {text}</p>"
        why = render.line(choice.why[lang])
        answers.append(f'<li data-id="{choice.id}"{mark}>{told}\n<p>{why}</p></li>')
    return (
        f'<ul class="choices">{"".join(choices)}</ul>',
        f'<ul class="answers">{"".join(answers)}</ul>',
    )


def output_parts(question: Question, lang: str, render: Renderers) -> tuple[str, str]:
    """Return the rules of the comparison, and the expected and the known wrong outputs."""
    say = words("quiz", lang)
    traps = "".join(
        (
            f'<li class="trap"><p><strong>{say["wrong"]}:</strong></p>'
            f"{shown_code(trap.text.rstrip(chr(10)))}<p>{render.line(trap.why[lang])}</p></li>"
        )
        for trap in question.wrong
    )
    expected = (
        f'<li class="expected"><p><strong>{say["expected"]}</strong></p>'
        f"{shown_code(question.output.rstrip(chr(10)))}<p>{render.line(question.why[lang])}</p></li>"
    )
    return f'<p class="rules">{say["rules"]}</p>', f'<ul class="answers">{expected}{traps}</ul>'


def shown_number(value: str, unit: str) -> str:
    """Return a number and its unit."""
    return f"<code>{html.escape(value)}</code> {html.escape(unit)}".rstrip()


def unit_in(question: Question, lang: str) -> str:
    """Return the unit as a language shows it, empty without one."""
    return (question.unit_shown or {}).get(lang, "")


def number_parts(question: Question, lang: str, render: Renderers) -> tuple[str, str]:
    """Return the right and the known wrong numbers; no words about code."""
    say = words("quiz", lang)
    unit = unit_in(question, lang)
    units = html.escape("|".join(question.unit))
    traps = "".join(
        (
            f'<li class="trap" data-value="{html.escape(trap.text)}">'
            f"<p><strong>{say['wrong']}:</strong> {shown_number(trap.text, unit)}</p>"
            f"<p>{render.line(trap.why[lang])}</p></li>"
        )
        for trap in question.wrong
    )
    expected = (
        f'<li class="expected" data-value="{html.escape(question.output)}"'
        f' data-units="{units}" data-tolerance="{question.tolerance}">'
        f"<p><strong>{say['solution']}</strong> {shown_number(question.output, unit)}</p>"
        f"<p>{render.line(question.why[lang])}</p></li>"
    )
    return "", f'<ul class="answers">{expected}{traps}</ul>'


def order_parts(question: Question, lang: str, render: Renderers) -> tuple[str, str]:
    """Return the lines in a mixed order that is the same on every build, and the right order."""
    say = words("quiz", lang)
    every = [*question.lines, *(one.text for one in question.wrong)]
    mixed = sorted(
        every, key=lambda text: hashlib.sha256(f"{question.id}:{text}".encode()).digest()
    )
    # A mix that happens to show the answer is turned until it does not.
    for _ in every:
        if [text for text in mixed if text in question.lines] != question.lines:
            break
        mixed = [*mixed[1:], mixed[0]]
    pool = "".join(f"<li>{one_line(text)}</li>" for text in mixed)
    right = "".join(f"<li>{one_line(text)}</li>" for text in question.lines)
    extra = "".join(
        f"<li>{one_line(one.text)}: {render.line(one.why[lang])}</li>" for one in question.wrong
    )
    unused = f'<p>{say["extra"]}</p><ul class="extra">{extra}</ul>' if extra else ""
    answers = (
        f'<div class="answers"><ol class="right">{right}</ol>'
        f"<p>{render.line(question.why[lang])}</p>{unused}</div>"
    )
    return f'<ul class="pool">{pool}</ul>', answers


def open_parts(question: Question, lang: str, render: Renderers) -> tuple[str, str]:
    """Return the model answer and the points to look for."""
    say = words("quiz", lang)
    points = "".join(f"<li>{render.line(point[lang])}</li>" for point in question.points)
    model = render.text(question.model[lang])
    answers = (
        f'<div class="answers"><p><strong>{say["model"]}</strong></p>\n{model}'
        f'<p>{say["points"]}</p><ul class="points">{points}</ul></div>'
    )
    return "", answers


def question_item(
    question: Question, lang: str, render: Renderers, data: str = "", under: str = ""
) -> str:
    """Return one question of the list: what to pick from, and the answers in a closed box."""
    say = words("quiz", lang)
    code = question.code.rstrip("\n")
    if question.type == "line":
        width = len(str(len(code.split("\n"))))
        code = "\n".join(f"{at:>{width}}  {line}" for at, line in enumerate(code.split("\n"), 1))
    prompt = question.prompt[lang]
    # An open question may come from a self-check: it has paragraphs.
    asked = render.text(prompt) if question.type == "open" else f"<p>{render.line(prompt)}</p>"
    parts = {
        "output": output_parts,
        "number": number_parts,
        "order": order_parts,
        "open": open_parts,
    }
    rest, answers = parts.get(question.type, choice_parts)(question, lang, render)
    # The rules of an output stand with the question; the lines and choices stand beside it.
    inside, beside = (rest, "") if question.type == "output" else ("", rest)
    form = "" if question.type in {"choice", "line"} else f' data-type="{question.type}"'
    fixed = "" if question.shuffle else " data-fixed"
    return (
        f'<li data-id="{question.id}" data-rev="{question.rev}"{form}{data}{fixed}>\n'
        f'<div class="ask">{asked}{shown_code(code)}{inside}{under}</div>\n'
        f"{beside}\n"
        f"<details><summary>{say['answer']}</summary>\n"
        f"{answers}</details></li>"
    )


def said(say: dict[str, str]) -> str:
    """Return the words that the script shows, as attributes."""
    # These stand in the page itself.
    written = {"quiz", "answer", "know", "know-about"}
    return " ".join(
        f'data-{name}="{html.escape(say[name])}"' for name in say if name not in written
    )


def know_box(lang: str) -> str:
    """Return the offer to take the quiz of the block first; hidden without the script."""
    say = words("quiz", lang)
    return (
        f'<div id="know" hidden><span>{say["know-about"]}</span> '
        f'<button type="button" class="ui-chip">{say["know"]}</button></div>\n'
    )


def scripts(up: str, questions: list[Question]) -> str:
    """Return the scripts of a page with these questions."""
    rarer = any(question.type in RARER for question in questions)
    # course_schedule.js stands in the head of every page.
    names = [*(["course_kinds.js"] if rarer else []), "course_quiz.js"]
    style = f'<link rel="stylesheet" href="{up}course_kinds.css">\n' if rarer else ""
    return style + "".join(f'<script src="{up}{name}" defer></script>\n' for name in names)


class Placed(NamedTuple):
    """A quiz of one block on the site."""

    quiz: Quiz
    # The name of the block in the learner's log, and its names from before a rename.
    key: str
    was: list[str]
    title: str
    url: str


def old_names(placed: Placed) -> str:
    """Return the names of a block from before a rename, as an attribute for the script."""
    return f' data-was="{html.escape(" ".join(placed.was))}"' if placed.was else ""


def quizzed_script(placed: list[Placed]) -> str:
    """Return the quizzes of the site as a script, for the weakest blocks in the progress box."""
    blocks = [
        {
            "names": [one.key, *one.was],
            "title": one.title,
            "url": one.url,
            "questions": [[question.id, question.rev] for question in one.quiz.questions],
        }
        for one in placed
    ]
    return f"window.courseQuizzed = {json.dumps(blocks, ensure_ascii=False)};\n"


def warm_questions(quiz: Quiz) -> list[Question]:
    """Return the questions that can warm up: an `open` one takes long and nothing checks it."""
    return [question for question in quiz.questions if question.type != "open"]


def warm_section(placed: Placed, lang: str, source: str, render: Renderers) -> str:
    """Return the warm-up of a later block: questions of the earlier one, `placed`.

    All of them are in the list for the script to choose from; the fixed ones, the first, are in
    sight without it. `source` is the link to the earlier block.
    """
    questions = warm_questions(placed.quiz)
    if not questions:
        return ""
    say = words("warm", lang)
    fixed = "" if placed.quiz.shuffle else " data-fixed"
    items = "\n".join(
        question_item(question, lang, render, "" if at < WARM_QUESTIONS else " hidden")
        for at, question in enumerate(questions)
    )
    return (
        f'<section id="warm-up" data-quiz="{html.escape(placed.key)}"{old_names(placed)}{fixed}'
        f' data-pick="{WARM_QUESTIONS}" {said(words("quiz", lang))}>\n'
        f"<h2>{say['warm']}</h2>\n<p>{say['from'].format(block=source)}</p>\n"
        f'<ol class="questions">\n{items}\n</ol>\n</section>\n<hr>\n'
    )


def quiz_section(placed: Placed, lang: str, render: Renderers) -> str:
    """Return the quiz of a block page."""
    say = words("quiz", lang)
    quiz, key = placed.quiz, placed.key
    fixed = "" if quiz.shuffle else " data-fixed"
    items = "\n".join(question_item(question, lang, render) for question in quiz.questions)
    return (
        f'<section id="quiz" data-quiz="{html.escape(key)}"{old_names(placed)}{fixed}'
        f" {said(say)}>\n"
        f'<h2>{say["quiz"]}</h2>\n<ol class="questions">\n{items}\n</ol>\n</section>\n'
    )


def due_section(
    placed: list[Placed],
    course: list[str],
    blocks: list[str],
    lang: str,
    render: Renderers,
) -> str:
    """Return the body of the page of what is due today, over all quizzes of the site.

    `course` holds the names of this course and `blocks` those of the site's blocks: a question that
    was removed from either is not another course's.
    """
    say = words("due", lang)
    data = said(words("quiz", lang) | say)
    items: list[str] = []
    for one in placed:
        old = f' data-was="{html.escape(" ".join(one.was))}"' if one.was else ""
        under = f'<p class="from"><a href="{html.escape(one.url)}">{html.escape(one.title)}</a></p>'
        fixed = "" if one.quiz.shuffle else " data-fixed"
        data_of = f' data-quiz="{html.escape(one.key)}"{old}{fixed}'
        items += [
            question_item(question, lang, render, data_of, under) for question in one.quiz.questions
        ]
    return (
        f"<h1>{say['due']}</h1>\n<noscript><p>{say['noscript']}</p></noscript>\n"
        f'<section id="quiz" data-courses="{html.escape(" ".join(course))}"'
        f' data-blocks="{html.escape(" ".join(blocks))}" {data}>\n'
        f'<ol class="questions" hidden>\n{chr(10).join(items)}\n</ol>\n</section>\n'
        f"{scripts('', [question for one in placed for question in one.quiz.questions])}"
    )


def pack_choices(question: Question, lang: str) -> list[str]:
    """Return the choices of a `choice` or `line` question, each with its verdict."""
    say = words("quiz", lang)
    code = question.code.rstrip("\n").split("\n")
    lines: list[str] = []
    for choice in question.choices:
        if question.type == "line":
            number_of = int(choice.id)
            text = f"{say['line'].format(number=number_of)} `{code[number_of - 1].strip()}`"
        else:
            text = choice.text[lang]
        verdict = say["correct"] if choice.correct else say["wrong"]
        lines.append(f"- {verdict}: {text}: {choice.why[lang]}")
    return ["\n".join(lines)]


def number_answers(question: Question, lang: str) -> list[str]:
    """Return the right and the known wrong numbers of a question as paragraphs."""
    say = words("quiz", lang)
    unit = unit_in(question, lang)
    paragraphs = [f"{say['solution']} {question.output} {unit}".rstrip(), question.why[lang]]
    for trap in question.wrong:
        paragraphs += [f"{say['wrong']}: {trap.text} {unit}".rstrip(), trap.why[lang]]
    return paragraphs


def pack_answers(question: Question, lang: str) -> list[str]:
    """Return the answers and explanations of one question as paragraphs."""
    say = words("quiz", lang)
    if question.type == "number":
        return number_answers(question, lang)
    if question.type == "output":
        paragraphs = [say["expected"], fenced(question.output), question.why[lang]]
        for trap in question.wrong:
            paragraphs += [f"{say['wrong']}:", fenced(trap.text), trap.why[lang]]
        return paragraphs
    if question.type == "order":
        extra = [f"- `{one.text}`: {one.why[lang]}" for one in question.wrong]
        unused = [say["extra"], "\n".join(extra)] if extra else []
        return [fenced("\n".join(question.lines)), question.why[lang], *unused]
    if question.type == "open":
        points = "\n".join(f"- {point[lang]}" for point in question.points)
        return [say["model"], question.model[lang], say["points"], points]
    return pack_choices(question, lang)


def pack_quiz(content: bytes, languages: list[str], lang: str) -> tuple[str, list[str]]:
    """Return a quiz as Markdown in one language, and what is wrong with the file."""
    quiz, problems = parse_quiz(content, languages)
    if quiz is None or problems:
        return "", problems or ["cannot be read"]
    parts: list[str] = []
    for at, question in enumerate(quiz.questions, 1):
        parts += [f"### {words('quiz', lang)['item']} {at}", question.prompt[lang]]
        if question.code.strip():
            parts.append(fenced(question.code))
        parts += pack_answers(question, lang)
    return "\n\n".join(parts), []


def yaml_text(text: str, indent: int) -> str:
    """Return a YAML value that a person can edit: several lines as a block."""
    if "\n" not in text:
        return json.dumps(text, ensure_ascii=False)
    pad = " " * indent
    return "|-\n" + "\n".join(f"{pad}{line}".rstrip() for line in text.split("\n"))


def draft(name: str, files: dict[str, bytes], languages: list[str]) -> tuple[str, int]:
    """Turn the self-check of a block into `open` questions; return the file and their count.

    What the self-check does not hold is left as a gap that `check` refuses: the id and the points.
    """
    checks: dict[str, list[tuple[str, str]]] = {}
    for lang in languages:
        file = files.get(f"self-check.{lang}.md")
        if file is None:
            message = f"{name}: no self-check.{lang}.md"
            raise SystemExit(message)
        items = study_items(file.decode("utf-8"))
        if not items or any(len(item.parts) != 1 for item in items):
            message = f"{name}/self-check.{lang}.md: each question needs one `### ` answer"
            raise SystemExit(message)
        checks[lang] = [
            (f"{item.title}\n\n{item.body}".strip(), item.parts[0][1]) for item in items
        ]
    counts = {len(items) for items in checks.values()}
    if len(counts) > 1:
        message = f"{name}: the number of questions differs between the languages"
        raise SystemExit(message)
    out = [
        f"# A draft from the self-check. Write each id and its points where `{GAP}` stands.",
        f"format: {FORMAT}",
        "questions:",
    ]
    for at in range(counts.pop()):
        out += [f"  - id: {GAP}-{at + 1}", "    type: open"]
        for key, part in (("prompt", 0), ("answer", 1)):
            out.append(f"    {key}:")
            out += [f"      {lang}: {yaml_text(checks[lang][at][part], 8)}" for lang in languages]
        out.append("    points:")
        gap = ", ".join(f'{lang}: "{GAP}: a thing a good answer says"' for lang in languages)
        out += [f"      - {{{gap}}}"] * POINTS.start
    return "\n".join(out) + "\n", len(checks[languages[0]])
