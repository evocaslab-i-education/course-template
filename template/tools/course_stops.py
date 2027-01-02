"""Say where learners stop, from a folder of share files (course-share/1, course_share.js).

A file is untrusted: it is checked whole and refused whole, and the others are still counted.
A report has blocks, questions and choices only: no name of a person and no name of a file.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import TYPE_CHECKING, NamedTuple, cast

from course_map import load

if TYPE_CHECKING:
    from pathlib import Path

FORMAT = "course-share/1"
# Below this many learners the report gives counts only: a percentage of a few people says little,
# and it is nearly a statement about each of them.
FEWEST = 5
LIMIT = 1024 * 1024
MOST = 5000
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
BLOCK = re.compile(rf"{SLUG.pattern}/{SLUG.pattern}")
WEEK = re.compile(r"\d{4}-W\d\d")
LONGEST = 200
LARGEST = 1_000_000
RESULTS = ("right", "wrong", "partly")
BLOCK_KEYS = {"block", "version", "finished"}
ANSWER_KEYS = {"block", "q", "rev", "tries", "first", "week"}
OPTIONAL_KEYS = frozenset({"pick", "later"})
# Why a file is refused.
NO_MORE: frozenset[str] = frozenset()
DAMAGED = "damaged"
FOREIGN = "not a share file"
OTHER = "of another course"
LARGE = "too large"
SPECIAL = "not a file"
UNREADABLE = "cannot be read"


class RefusedError(Exception):
    """A file that is not counted; the message says why, without any text of the file."""


class Answer(NamedTuple):
    """One question as one learner answered it."""

    block: str
    q: str
    rev: int
    first: str
    pick: tuple[str, ...]
    later: str


class Share(NamedTuple):
    """What one file says: the blocks with whether they are finished, and the answers."""

    blocks: dict[str, bool]
    answers: list[Answer]


def mapping(value: object, keys: set[str], optional: frozenset[str] = NO_MORE) -> dict[str, object]:
    """Return an object that has these keys and no others."""
    if isinstance(value, dict):
        found = cast("dict[str, object]", value)
        if keys <= found.keys() <= keys | optional:
            return found
    raise RefusedError(DAMAGED)


def matched(value: object, pattern: re.Pattern[str]) -> str:
    """Return a short text of this form."""
    if isinstance(value, str) and len(value) <= LONGEST and pattern.fullmatch(value):
        return value
    raise RefusedError(DAMAGED)


def count(value: object) -> int:
    """Return a whole number from 1 up."""
    if type(value) is int and 1 <= value <= LARGEST:
        return value
    raise RefusedError(DAMAGED)


def result(value: object) -> str:
    """Return a result of an answer."""
    if isinstance(value, str) and value in RESULTS:
        return value
    raise RefusedError(DAMAGED)


def items(value: object) -> list[object]:
    """Return a list that is not too long."""
    if isinstance(value, list) and len(cast("list[object]", value)) <= MOST:
        return cast("list[object]", value)
    raise RefusedError(DAMAGED)


def parse_answer(value: object) -> Answer:
    """Read one line of `answers`."""
    found = mapping(value, ANSWER_KEYS, OPTIONAL_KEYS)
    _ = count(found["tries"]), matched(found["week"], WEEK)
    return Answer(
        matched(found["block"], BLOCK),
        matched(found["q"], SLUG),
        count(found["rev"]),
        result(found["first"]),
        tuple(matched(one, SLUG) for one in items(found.get("pick", []))),
        result(found["later"]) if "later" in found else "",
    )


def parse(content: bytes, course: str) -> Share:
    """Read a share file of this course, or refuse it."""
    if len(content) > LIMIT:
        raise RefusedError(LARGE)
    try:
        value = cast("object", json.loads(content.decode("utf-8")))
    except (ValueError, RecursionError):
        raise RefusedError(FOREIGN) from None
    if not isinstance(value, dict) or cast("dict[str, object]", value).get("format") != FORMAT:
        raise RefusedError(FOREIGN)
    found = mapping(cast("object", value), {"format", "course", "blocks", "answers"})
    if found["course"] != course:
        raise RefusedError(OTHER)
    blocks: dict[str, bool] = {}
    for item in items(found["blocks"]):
        one = mapping(item, BLOCK_KEYS)
        name = matched(one["block"], BLOCK)
        _ = count(one["version"])
        if name in blocks or not isinstance(one["finished"], bool):
            raise RefusedError(DAMAGED)
        blocks[name] = one["finished"]
    answers = [parse_answer(item) for item in items(found["answers"])]
    asked = {(one.block, one.q) for one in answers}
    if len(asked) != len(answers) or any(one.block not in blocks for one in answers):
        raise RefusedError(DAMAGED)
    return Share(blocks, answers)


def read_file(path: Path, course: str) -> Share:
    """Read one file of the folder, or refuse it."""
    if not path.is_file():
        raise RefusedError(SPECIAL)
    try:
        with path.open("rb") as file:
            content = file.read(LIMIT + 1)
    except OSError:
        raise RefusedError(UNREADABLE) from None
    return parse(content, course)


def read_folder(folder: Path, course: str) -> tuple[list[Share], list[str]]:
    """Return the shares of a folder and a line for each refused file: its place, not its name."""
    if not folder.is_dir():
        message = f"course stops: {folder} is not a folder"
        raise SystemExit(message)
    paths = sorted(path for path in folder.iterdir() if not path.name.startswith("."))
    shares: list[Share] = []
    refused: list[str] = []
    for place, path in enumerate(paths, 1):
        try:
            shares.append(read_file(path, course))
        except RefusedError as error:
            refused.append(f"file {place} of {len(paths)}, by name: {error}")
    return shares, refused


def common_wrong(answers: list[Answer]) -> dict[str, object] | None:
    """Return the wrong first answer that most learners gave, or None."""
    wrong = Counter((one.q, one.rev, one.pick) for one in answers if one.first == "wrong")
    if not wrong:
        return None
    (q, rev, pick), learners = min(wrong.items(), key=lambda found: (-found[1], found[0]))
    return {"q": q, "rev": rev, "pick": list(pick), "learners": learners}


def block_row(name: str, shares: list[Share]) -> dict[str, object]:
    """Return the numbers of one block."""
    own = [share for share in shares if name in share.blocks]
    answers = [one for share in own for one in share.answers if one.block == name]
    later = [one for one in answers if one.later]
    return {
        "block": name,
        "started": len(own),
        "finished": sum(share.blocks[name] for share in own),
        "first_right": sum(one.first == "right" for one in answers),
        "first_answers": len(answers),
        "first_learners": sum(any(one.block == name for one in share.answers) for share in own),
        "wrong": common_wrong(answers),
        "later_right": sum(one.later == "right" for one in later),
        "later_answers": len(later),
        "later_learners": sum(
            any(one.block == name and one.later for one in share.answers) for share in own
        ),
    }


def weakness(row: dict[str, object]) -> tuple[float, float, str]:
    """Return the key that puts the weakest block first: right at the first try, then finished."""
    finished = cast("int", row["finished"]) / cast("int", row["started"])
    asked = cast("int", row["first_answers"])
    first = cast("int", row["first_right"]) / asked if asked else finished
    return first, finished, cast("str", row["block"])


def stops(shares: list[Share]) -> list[dict[str, object]]:
    """Return a row for every block in the files, the weakest first."""
    names = {name for share in shares for name in share.blocks}
    return sorted((block_row(name, shares) for name in names), key=weakness)


def ratio(right: object, all_of: object, learners: object) -> str:
    """Return a count, with a percentage only when enough learners stand behind it."""
    right, all_of = cast("int", right), cast("int", all_of)
    if not all_of:
        return "no answers"
    share = f" ({round(100 * right / all_of)} %)" if cast("int", learners) >= FEWEST else ""
    return f"{right} of {all_of}{share}"


def row_lines(row: dict[str, object]) -> list[str]:
    """Return the words about one block."""
    started = cast("int", row["started"])
    wrong = cast("dict[str, object] | None", row["wrong"])
    answer = "none"
    if wrong:
        pick = ", ".join(cast("list[str]", wrong["pick"])) or "no choice recorded"
        answer = f"question {wrong['q']}: {pick} (learners: {wrong['learners']})"
    return [
        str(row["block"]),
        f"  started: {started}, finished: {ratio(row['finished'], started, started)}",
        "  right at the first try: "
        + ratio(row["first_right"], row["first_answers"], row["first_learners"]),
        f"  most common wrong answer: {answer}",
        "  right again after a week: "
        + ratio(row["later_right"], row["later_answers"], row["later_learners"]),
    ]


def report_stops(root: Path, folder: Path, *, as_json: bool) -> int:
    """Print where learners stop; 1 when no file could be counted."""
    shares, refused = read_folder(folder, load(root)["course"])
    rows = stops(shares)
    if as_json:
        found = {"files": len(shares), "refused": refused, "blocks": rows}
        print(json.dumps(found, ensure_ascii=False, indent=2))
    else:
        print(f"course stops: {len(shares)} files counted, {len(refused)} refused; weakest first")
        if len(shares) < FEWEST:
            print(f"Fewer than {FEWEST} files: a small group, read the counts with care.")
        for line in refused:
            print(f"refused: {line}")
        for row in rows:
            print("\n".join(row_lines(row)))
    return 0 if shares else 1
