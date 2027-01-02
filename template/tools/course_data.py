"""Changing data of an exercise: one start number gives one task, here and in `course_tasks.js`.

A task file says what changes (`data`), what is calculated from it (`calc`) and the limits that
every task keeps (`keep`). The operations are a fixed set; no text of a data file is ever run
(docs/tasks.md). `make` here and `make` in the page script give the same task.
"""

from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable

# How many start numbers `check` walks.
STARTS = 1000
# Data that gives fewer different tasks than this hardly changes.
FEWEST_TASKS = 8
# A `{name}` that no value replaced.
BLANK = re.compile(r"\{[A-Za-z_]\w*\}")

type Data = dict[str, object]


def first_hash(text: str) -> int:
    """FNV-1a over the UTF-8 bytes, as `hash` in course_quiz.js."""
    value = 0x811C9DC5
    for byte in text.encode():
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def generator(seed: int) -> Callable[[], float]:
    """Return mulberry32, the small generator of course_quiz.js: the same numbers everywhere."""
    state = seed

    def following() -> float:
        nonlocal state
        state = (state + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((state ^ (state >> 15)) * (state | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return (t ^ (t >> 14)) / 4294967296

    return following


def below(number: Callable[[], float], count: int) -> int:
    """Return a whole number from 0 to `count` - 1."""
    return math.floor(number() * count)


def whole_number(rule: Data, key: str, default: int = 0) -> int:
    """Return a number of a rule."""
    value = rule.get(key, default)
    return value if isinstance(value, int) else default


def drawn(rule: Data, number: Callable[[], float], values: Data) -> object:
    """Return one value of `data`: from a list, from a range, or several different ones."""
    if "pick" in rule:
        choices = cast("list[object]", rule["pick"])
        return choices[below(number, len(choices))]
    if "one_of" in rule:
        choices = cast("list[object]", values[str(rule["one_of"])])
        return choices[below(number, len(choices))]
    low, step = whole_number(rule, "from"), whole_number(rule, "step", 1)
    size = (whole_number(rule, "to") - low) // step + 1
    if "count" not in rule:
        return low + step * below(number, size)
    pool = [low + step * index for index in range(size)]
    count = min(whole_number(rule, "count"), size)
    for index in range(count):
        other = index + below(number, size - index)
        pool[index], pool[other] = pool[other], pool[index]
    return sorted(pool[:count]) if rule.get("sorted") else pool[:count]


def fits(condition: Data, value: object) -> bool:
    """Say whether a value meets `{is: x}`, `{min: n}` and `{max: n}`."""
    if "is" in condition and value != condition["is"]:
        return False
    if "min" in condition and cast("int", value) < cast("int", condition["min"]):
        return False
    return not ("max" in condition and cast("int", value) > cast("int", condition["max"]))


def halving(numbers: list[int], wanted: int) -> int | None:
    """Return the comparisons of a binary search of a sorted list until it finds `wanted`."""
    low, high, steps = 0, len(numbers) - 1, 0
    while low <= high:
        middle = (low + high) // 2
        steps += 1
        if numbers[middle] == wanted:
            return steps
        if numbers[middle] < wanted:
            low = middle + 1
        else:
            high = middle - 1
    return None


def matched(table: list[Data], values: Data) -> object:
    """Return `then` of the one row whose `when` fits; None for no row or for two."""
    found = [
        row["then"]
        for row in table
        if all(
            fits(cast("Data", condition), values[name])
            for name, condition in cast("Data", row["when"]).items()
        )
    ]
    return found[0] if len(found) == 1 else None


def median(numbers: list[int]) -> int | None:
    """Return the median; one between two numbers is refused, it would be a fraction."""
    ordered = sorted(numbers)
    low, high = ordered[(len(ordered) - 1) // 2], ordered[len(ordered) // 2]
    return (low + high) // 2 if (low + high) % 2 == 0 else None


# The operations on one value; `match` and `halving` read more than one.
ON_ONE: dict[str, Callable[[object], object]] = {
    "value": lambda value: value,
    "binary": lambda value: f"{cast('int', value):b}",
    "ones": lambda value: f"{cast('int', value):b}".count("1"),
    "sum": lambda value: sum(cast("list[int]", value)),
    "median": lambda value: median(cast("list[int]", value)),
}


def calculated(rule: Data, values: Data) -> object:
    """Return the result of one operation; None when there is no single answer."""
    op = str(rule.get("op"))
    if op == "match":
        return matched(cast("list[Data]", rule["table"]), values)
    value = values[str(rule["of"])]
    if op == "halving":
        return halving(cast("list[int]", value), cast("int", values[str(rule["find"])]))
    return ON_ONE[op](value)


def walked(start: int) -> int:
    """Return the start number among those that `check` walks: no other one is ever given."""
    return (start - 1) % STARTS + 1


def values_of(task: Data, start: int) -> Data:
    """Return the values of `data` and `calc` for a start number."""
    values: Data = {}
    for name, rule in cast("Data", task.get("data") or {}).items():
        values[name] = drawn(cast("Data", rule), generator(first_hash(f"{start}:{name}")), values)
    for name, rule in cast("Data", task.get("calc") or {}).items():
        values[name] = calculated(cast("Data", rule), values)
    return values


def shown(value: object) -> str:
    """Return a value as it stands in a text."""
    if isinstance(value, list):
        return ", ".join(shown(item) for item in cast("list[object]", value))
    return "" if value is None else str(value)


def filled(node: object, values: Data) -> object:
    """Return the task with each `{name}` of its texts replaced by the value."""
    if isinstance(node, str):
        for name, value in values.items():
            node = node.replace("{" + name + "}", shown(value))
        return node
    if isinstance(node, list):
        return [filled(item, values) for item in cast("list[object]", node)]
    if isinstance(node, dict):
        return {key: filled(item, values) for key, item in cast("Data", node).items()}
    return node


def make(task: Data, start: int) -> Data:
    """Return the task of a start number; a task without `data` is returned as it is."""
    if not task.get("data"):
        return task
    values = values_of(task, start)
    fixed = {key: item for key, item in task.items() if key not in {"data", "calc", "keep", "say"}}
    made = cast("Data", filled(fixed, values))
    return made | {key: task[key] for key in ("say",) if key in task}


def same_task(values: Data) -> str:
    """Return the values as one text; the same numbers in another order are the same task."""
    parts = [
        (name, sorted(map(repr, cast("list[object]", v))) if isinstance(v, list) else repr(v))
        for name, v in values.items()
    ]
    return repr(parts)


def twice_read(options: list[Data]) -> bool:
    """Say whether two options read the same in some language: a learner cannot choose."""
    texts = [option.get("text") for option in options]
    read = [
        (lang, str(text))
        for entry in texts
        for lang, text in (cast("Data", entry) if isinstance(entry, dict) else {"": entry}).items()
    ]
    return len(set(read)) != len(read)


def line_fault(task: Data, line: Data) -> str:
    """Return what is wrong with one line of a made task, else an empty text."""
    answers = line.get("answer")
    wanted = cast("list[object]", answers) if isinstance(answers, list) else [answers]
    if task.get("kind") == "text":
        blank = BLANK.search(" ".join(str(item) for item in wanted))
        return f"{blank[0]} is not a value of data or calc" if blank else ""
    options = cast("list[Data]", line.get("options") or task.get("options") or [])
    if not {str(item) for item in wanted} <= {str(option["id"]) for option in options}:
        return "the answer is not an option"
    return "two options read the same" if twice_read(options) else ""


def walk_problems(task: Data, where: str) -> list[str]:
    """Walk many start numbers: one answer each, inside the limits, and data that really changes."""
    seen: set[str] = set()
    for start in range(1, STARTS + 1):
        values = values_of(task, start)
        # The same numbers in another order are the same task.
        seen.add(same_task(values))
        again = (
            f"at start number {start} ({', '.join(f'{k}={shown(v)}' for k, v in values.items())})"
        )
        missing = [name for name, value in values.items() if value is None]
        if missing:
            return [f"{where}: no single answer for {missing[0]} {again}"]
        for limit in cast("list[Data]", task.get("keep") or []):
            if not fits(limit, values[str(limit["value"])]):
                return [f"{where}: {limit['value']} leaves its limits {again}"]
        made = make(task, start)
        for line in cast("list[Data]", made.get("lines") or []):
            if fault := line_fault(made, line):
                return [f"{where}: line {line['id']}: {fault} {again}"]
    if len(seen) < FEWEST_TASKS:
        return [f"{where}: the data gives only {len(seen)} different tasks"]
    return []
