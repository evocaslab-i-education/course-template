"""Five rules of a block that teaches, as far as a file can show them, and the trials by people.

`check` warns about each rule a lesson or practice misses (docs/teaching.md), in the language of the
course. The marks that it looks for (`**Your turn**`, `## From memory`) stand in the word files.
`teaching` lists the blocks by score, lowest first. A `ready` block needs one recorded trial by a
person in `trials.yaml` (format `trial/1`), which has no room for a text about the person.
"""

from __future__ import annotations

import re
from datetime import date
from typing import TYPE_CHECKING, NamedTuple, cast

import yaml
from course_exercises import MISTAKES_FILE, exercises
from course_map import load, words
from course_markdown import QUIZ_FILE
from course_quiz import twice_keys
from course_study import PRACTISED, local_files

if TYPE_CHECKING:
    from pathlib import Path

    from course_map import Block, Course

TRIALS_FILE = "trials.yaml"
FORMAT = "trial/1"
TRIAL_KEYS = {"date", "finished", "minutes", "stopped_at", "first_wrong", "later"}
LATER_KEYS = {"date", "right"}
SETTINGS = {"ready_without_trial"}
MOST_TERMS = 5
FENCE = re.compile(r"^[ \t>]*(```|~~~)")
CODE = re.compile(r"`([^`\n]+)`")
APOSTROPHES = str.maketrans({"\u2019": "'", "\u02bc": "'"})


class Line(NamedTuple):
    """A line of a text outside of code fences."""

    # The number of the `##` part, 0 before the first.
    part: int
    heading: bool
    text: str


class Score(NamedTuple):
    """The rules of one block."""

    block: str
    applicable: int
    # The rules that the block misses, each with what to write.
    missing: list[tuple[str, str]]
    tried: bool

    @property
    def followed(self) -> int:
        """Return how many rules the block follows."""
        return self.applicable - len(self.missing)


def plain(text: str) -> str:
    """Return a text as the marks are compared: no capitals, one apostrophe."""
    return text.translate(APOSTROPHES).casefold()


def lines_of(text: str) -> list[Line]:
    """Return the lines of a text without its code fences, each with its part."""
    found: list[Line] = []
    part, fence = 0, ""
    for line in text.split("\n"):
        mark = FENCE.match(line)
        if fence:
            fence = "" if mark and mark[1] == fence else fence
            continue
        if mark:
            fence = mark[1]
            continue
        heading = line.startswith("## ")
        part += heading
        found.append(Line(part, heading, line))
    return found


def marked(line: Line, phrases: list[str]) -> bool:
    """Say whether a heading names a mark, or a paragraph starts with it in bold."""
    text = plain(line.text)
    if line.heading or text.startswith("### "):
        return any(plain(phrase) in text for phrase in phrases)
    return any(text.startswith(f"**{plain(phrase)}") for phrase in phrases)


def recalls(lines: list[Line], phrase: str) -> bool:
    """Say whether the first `##` part is the one from memory and asks something."""
    first = [line for line in lines if line.part == 1]
    return (
        bool(first)
        and plain(phrase) in plain(first[0].text)
        and any("?" in line.text for line in first[1:])
    )


def task_early(lines: list[Line], marks: dict[str, str]) -> bool:
    """Say whether the learner does something before the second part with something new."""
    new = [
        line.part
        for line in lines
        if line.heading and plain(marks["recall"]) not in plain(line.text)
    ]
    limit = new[1] if len(new) > 1 else len(lines)
    return any(
        line.part < limit and marked(line, [marks["turn"], marks["guess"]]) for line in lines
    )


def new_terms(lines: list[Line], marks: dict[str, str], known: set[str]) -> list[str]:
    """Return the words in code before the first task that no required block has."""
    found: dict[str, None] = {}
    for line in lines:
        if marked(line, [marks["turn"], marks["guess"], marks["goal"]]):
            break
        if plain(marks["recall"]) not in plain(line.text):
            found.update(dict.fromkeys(in_code(line.text)))
    return [term for term in found if term not in known]


def in_code(text: str) -> list[str]:
    """Return the words in code of a text."""
    return cast("list[str]", CODE.findall(text))


def read_text(root: Path, block: str, lang: str) -> str:
    """Return the text of a block in a language, "" without one."""
    file = root / "blocks" / block / f"{lang}.md"
    return file.read_text(encoding="utf-8", errors="replace") if file.is_file() else ""


def known_terms(root: Path, course: Course, block: Block) -> set[str]:
    """Return the words in code of the blocks of this course that this one requires."""
    blocks = {one["id"]: one for one in course["blocks"]}
    seen: set[str] = set()
    queue = list(block["requires"])
    while queue:
        name = queue.pop()
        if name in blocks and name not in seen:
            seen.add(name)
            queue += blocks[name]["requires"]
    return {term for name in seen for term in in_code(read_text(root, name, course["language"]))}


def has_earlier(course: Course, block: Block) -> bool:
    """Say whether a learner meets another block before this one."""
    return bool(block["requires"]) or any(
        block["id"] in path["blocks"][1:] for path in course["paths"]
    )


def loaded(content: bytes) -> object:
    """Return the data of a YAML file, None when it cannot be read."""
    try:
        return cast("object", yaml.safe_load(content.decode("utf-8")))
    except (UnicodeDecodeError, yaml.YAMLError, ValueError):
        return None


def mapping(value: object) -> dict[object, object]:
    """Return a mapping, or an empty one."""
    return cast("dict[object, object]", value) if isinstance(value, dict) else {}


def listed(value: object) -> list[object]:
    """Return a list, or an empty one."""
    return cast("list[object]", value) if isinstance(value, list) else []


def unrecorded(files: dict[str, bytes]) -> tuple[bool, list[int]]:
    """Return whether the block has Python exercises, and those without a recorded wrong answer."""
    numbers = sorted({e.number for e in exercises(files)[0] if e.file.endswith(".py")})
    recorded = mapping(mapping(loaded(files.get(MISTAKES_FILE, b""))).get("exercises"))
    return bool(numbers), [number for number in numbers if not mapping(recorded.get(number))]


def score(root: Path, course: Course, block: Block) -> Score | None:
    """Return the rules of a block with a text to learn from, else None."""
    text = read_text(root, block["id"], course["language"])
    if block["kind"] not in PRACTISED or block["status"] == "stub" or not text:
        return None
    marks = words("teaching", course["language"])
    lines = lines_of(text)
    files = local_files(root, block["id"])
    has_code, unnamed = unrecorded(files)
    terms = new_terms(lines, marks, known_terms(root, course, block))
    rules: list[tuple[str, bool, bool, str]] = [
        (
            "recall",
            has_earlier(course, block),
            recalls(lines, marks["recall"]),
            f"start with `## {marks['recall']}` and a question on an earlier block",
        ),
        (
            "early-task",
            True,
            task_early(lines, marks),
            f"put `**{marks['turn']}**` or `**{marks['guess']}**` before the second new part",
        ),
        (
            "open-task",
            True,
            any(marked(line, [marks["goal"]]) for line in lines),
            f"end with a task that names only the goal: `**{marks['goal']}**`",
        ),
        (
            "wrong-answers",
            has_code,
            not unnamed,
            f"{MISTAKES_FILE} has none for exercise {', '.join(map(str, unnamed))}",
        ),
        (
            "terms",
            True,
            len(terms) <= MOST_TERMS,
            f"{len(terms)} new words in code before the first task, at most {MOST_TERMS}",
        ),
    ]
    applicable = [rule for rule in rules if rule[1]]
    missing = [(name, how) for name, _, followed, how in applicable if not followed]
    return Score(block["id"], len(applicable), missing, tried(files))


def scores(root: Path) -> list[Score]:
    """Return the scores of the blocks of a course."""
    course = load(root)
    return [found for block in course["blocks"] if (found := score(root, course, block))]


def teaching_warnings(root: Path, course: Course) -> list[str]:
    """Return one warning per block that misses a rule."""
    found = [score(root, course, block) for block in course["blocks"]]
    return [
        f"{one.block}: teaching {one.followed}/{one.applicable} (docs/teaching.md): "
        + "; ".join(f"{name}: {how}" for name, how in one.missing)
        for one in found
        if one and one.missing
    ]


def tried(files: dict[str, bytes]) -> bool:
    """Say whether a person finished the block in a recorded trial."""
    trials = listed(mapping(loaded(files.get(TRIALS_FILE, b""))).get("trials"))
    return any(mapping(trial).get("finished") is True for trial in trials)


def targets(files: dict[str, bytes]) -> set[str]:
    """Return what `first_wrong` may name: an exercise, a task of the page or a question."""
    quiz = listed(mapping(loaded(files.get(QUIZ_FILE, b""))).get("questions"))
    return (
        {f"exercise-{found.number}" for found in exercises(files)[0]}
        | {name.removesuffix(".yaml") for name in files if re.fullmatch(r"task-\d+\.yaml", name)}
        | {str(mapping(question).get("id")) for question in quiz}
    )


def whole(value: object) -> bool:
    """Say whether a value is a whole number above 0."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def day(value: object) -> bool:
    """Say whether a value is a date without a time."""
    return type(value) is date


def trial_problems(entry: object, names: set[str]) -> list[str]:
    """Return what is wrong in one trial."""
    trial = mapping(entry)
    later = mapping(trial.get("later"))
    checks = [
        (not set(trial) - TRIAL_KEYS, f"only the keys {', '.join(sorted(TRIAL_KEYS))}"),
        (day(trial.get("date")), "date is not a day such as 2027-01-31"),
        (isinstance(trial.get("finished"), bool), "finished is not true or false"),
        (whole(trial.get("minutes")), "minutes is not a whole number above 0"),
        (
            "stopped_at" not in trial or whole(trial["stopped_at"]),
            "stopped_at is not the number of a part",
        ),
        (
            "first_wrong" not in trial or str(trial["first_wrong"]) in names,
            "first_wrong is not exercise-<n>, task-<n> or a question id of this block",
        ),
        (
            "later" not in trial
            or (
                set(later) == LATER_KEYS and day(later["date"]) and isinstance(later["right"], bool)
            ),
            "later is not {date, right}",
        ),
    ]
    return [problem for right, problem in checks if not right]


def file_problems(name: str, files: dict[str, bytes]) -> list[str]:
    """Return what is wrong in the `trials.yaml` of a block."""
    where = f"{name}/{TRIALS_FILE}"
    content = files.get(TRIALS_FILE)
    if content is None:
        return []
    # A comment or an anchor is the room that the keys leave for a name.
    if b"#" in content or b"&" in content:
        return [f"{where}: no comments and no anchors: nothing about the person belongs here"]
    data = mapping(loaded(content))
    if set(data) != {"format", "trials"} or data["format"] != FORMAT or not listed(data["trials"]):
        return [f"{where}: expected `format: {FORMAT}` and a list `trials`, nothing else"]
    if twice_keys(yaml.compose(content.decode("utf-8"))):
        return [f"{where}: a key stands twice"]
    names = targets(files)
    return [
        f"{where}: trial {number}: {problem}"
        for number, entry in enumerate(listed(data["trials"]), 1)
        for problem in trial_problems(entry, names)
    ]


def trial_findings(root: Path, course: Course) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) about the trials and the `ready` blocks without one."""
    settings = mapping(cast("object", course.get("teaching", {})))
    waiting = [str(name) for name in listed(settings.get("ready_without_trial"))]
    ids = {block["id"] for block in course["blocks"]}
    errors = [f"course.yaml: teaching: unknown key {key}" for key in set(settings) - SETTINGS]
    errors += [
        f"course.yaml: teaching.ready_without_trial: unknown block {name}"
        for name in waiting
        if name not in ids
    ]
    warnings: list[str] = []
    for block in course["blocks"]:
        name = block["id"]
        if not (root / "blocks" / name).is_dir():
            continue
        files = local_files(root, name)
        errors += file_problems(name, files)
        if block["status"] != "ready" or block["kind"] not in PRACTISED or tried(files):
            continue
        message = f"{name}: ready, but no person has finished it in a trial ({TRIALS_FILE})"
        (warnings if name in waiting else errors).append(message)
    return errors, warnings


def row_text(course: str, one: Score) -> str:
    """Return the line of a block in the list."""
    cells = (
        course,
        one.block,
        f"{one.followed}/{one.applicable}",
        "yes" if one.tried else "no",
        ", ".join(name for name, _ in one.missing) or "-",
    )
    return f"| {' | '.join(cells)} |\n"


def table(roots: list[Path]) -> str:
    """Return the blocks of the courses by score, the lowest first, as Markdown."""
    rows = [(load(root)["course"], one) for root in roots for one in scores(root)]
    # The lowest share first; of two alike, the one that more rules apply to.
    rows.sort(
        key=lambda row: (
            row[1].followed / row[1].applicable,
            -row[1].applicable,
            row[0],
            row[1].block,
        )
    )
    names = ("Course", "Block", "Rules", "Tried by a person", "Missing")
    head = f"| {' | '.join(names)} |\n{'| --- ' * len(names)}|\n"
    return head + "".join(row_text(course, one) for course, one in rows)
