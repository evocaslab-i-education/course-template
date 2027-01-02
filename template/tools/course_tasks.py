"""`blocks/<id>/task-<n>.yaml` (format `task/1`): an exercise that is answered on the page.

One file holds the lines of an exercise, the right answer of each and the reasons. The page gets it
as JSON in one language; `check_task` here and `check` in `course_tasks.js` judge the same JSON the
same way, so the command line and the page give the same verdict (docs/tasks.md).
"""

from __future__ import annotations

import html
import json
import re
import shlex
import sys
from pathlib import Path, PurePosixPath
from typing import cast

import yaml
from course_blocks import blocks_html
from course_data import make, shown, values_of, walk_problems, walked
from course_map import words
from course_markdown import sentence_html
from course_number import normal, quantity, readings

FORMAT = "task/1"
TASK_FILE = re.compile(r"^task-([1-9][0-9]*)\.yaml\Z")
KINDS = ("choose", "sort", "order", "table", "text", "examples")
SPACE = re.compile("[ \t\r\n\u00a0\u202f\u2009]+")
NUMBER = re.compile(r"-?[0-9]{1,9}")
# `before` names two lines: the first and the one that follows it.
PAIR = 2

# The page without a script shows the lines as a list; `course_tasks.js` puts the form in its place.
SECTION = """<section class="task" aria-labelledby="task-{number}">
<h2 id="task-{number}">{title}</h2>
<div class="task-prompt">{prompt}</div>
<div class="task-form">{lines}<noscript><p>{noscript}</p></noscript></div>
<script type="application/json">{data}</script></section>
"""

UNREADABLE = (UnicodeDecodeError, yaml.YAMLError)

type Data = dict[str, object]


def whole(value: object) -> int | None:
    """Return a whole number as a person types it (`1 000`), else None."""
    text = SPACE.sub("", str(value))
    return int(text) if NUMBER.fullmatch(text) else None


def mapping(value: object) -> Data:
    """Return a mapping with text keys, or an empty one."""
    if not isinstance(value, dict):
        return {}
    return {str(key): item for key, item in cast("dict[object, object]", value).items()}


def listed(value: object) -> list[object]:
    """Return a list; a single value becomes a list of one, nothing an empty one."""
    if value is None:
        return []
    return cast("list[object]", value) if isinstance(value, list) else [value]


def verdict(name: str, state: str, hint: object = "", why: object = "") -> Data:
    """Return what is said about one line."""
    return {"id": name, "state": state, "hint": hint, "why": why}


def check_number(line: Data, given: object) -> Data:
    """Judge a typed number with an optional unit; a wrong unit has its own words."""
    name, rule = str(line["id"]), mapping(line["number"])
    if not normal(given or ""):
        return verdict(name, "empty")
    value, unit = quantity(given)
    units = {normal(item).rstrip(".") for item in listed(rule.get("unit"))}
    if value is not None and unit and unit not in units:
        said = rule.get("wrong_unit") or line.get("why", "")
        return verdict(name, "wrong", line.get("hint", ""), said) | {"own": True}
    close = cast("float", rule.get("tolerance", 0)) + 1e-9
    wanted = [quantity(item)[0] for item in listed(line["answer"])]
    if any(w is not None and abs(read - w) <= close for read in readings(given) for w in wanted):
        return verdict(name, "right")
    return verdict(name, "wrong", line.get("hint", ""), line.get("why", ""))


def check_line(line: Data, given: object) -> Data:
    """Judge one line: `right`, `wrong` or `empty`, with its hint and reason."""
    if "number" in line:
        return check_number(line, listed(given)[0] if listed(given) else "")
    name = str(line["id"])
    got = {normal(item) for item in listed(given)} - {""}
    if not got:
        return verdict(name, "empty")
    accepted = {normal(item) for item in listed(line["answer"])}
    if line.get("many"):
        allowed = accepted | {normal(item) for item in listed(line.get("also"))}
        right = accepted <= got <= allowed
    else:
        right = len(got) == 1 and got <= accepted
    if right:
        return verdict(name, "right")
    special = {normal(key): text for key, text in mapping(line.get("wrong")).items()}
    own = next((special[item] for item in sorted(got) if item in special), None)
    said = verdict(name, "wrong", line.get("hint", ""), line.get("why", "") if own is None else own)
    return said | {"own": True} if own is not None else said


def rule_value(rule: list[object], number: int) -> int:
    """Return what the rule gives: the first step that reaches `number`."""
    for step in map(mapping, rule):
        upto = step.get("upto")
        if upto is None or number <= cast("int", upto):
            if "per" in step:
                return number // cast("int", step["per"])
            return cast("int", step.get("value", 0))
    return 0


def check_row(task: Data, row: object, name: str) -> tuple[Data, int | None]:
    """Judge one example; return the number it gives when it may count."""
    cells = [str(cell) for cell in listed(row)]
    cells += [""] * (2 - len(cells))
    number, value = whole(cells[0]), whole(cells[1])
    messages = mapping(task.get("messages"))
    step = cast("int", task.get("step", 1))
    if number is None or value is None or number <= 0 or number % step:
        return verdict(name, "wrong", messages.get("number", "")), None
    if value != rule_value(listed(task.get("rule")), number):
        return verdict(name, "wrong", messages.get("value", "")), None
    return verdict(name, "right"), number


def check_examples(task: Data, answers: Data) -> list[Data]:
    """Judge the examples, then whether they catch each wrong reading of the rule."""
    found: list[Data] = []
    numbers: list[int] = []
    for index, row in enumerate(listed(answers.get("rows"))[: cast("int", task["rows"])], 1):
        if not any(SPACE.sub("", str(cell)) for cell in listed(row)):
            continue
        line, number = check_row(task, row, f"row-{index}")
        found.append(line)
        if number is not None:
            numbers.append(number)
    if not found:
        return [verdict("row-1", "empty")]
    if any(line["state"] != "right" for line in found):
        return found
    for index, need in enumerate(map(mapping, listed(task.get("catch"))), 1):
        low, high = cast("int", need["from"]), cast("int", need["to"])
        if not any(low <= number <= high for number in numbers):
            hint, why = need.get("hint", ""), need.get("why", "")
            found.append(verdict(f"catch-{index}", "wrong", hint, why))
    return found


def check_order(task: Data, given: Data) -> list[Data]:
    """Judge places by `before`: any order with each place once that keeps the pairs is right."""
    places = [normal(mapping(option)["id"]) for option in listed(task.get("options"))]
    lines = [mapping(line) for line in listed(task["lines"])]
    put = {normal(line["id"]): normal(given.get(normal(line["id"]), "")) for line in lines}
    bad = {name for name, place in put.items() if place not in places}
    bad |= {name for name, place in put.items() if list(put.values()).count(place) > 1}
    for pair in listed(task["before"]):
        first, then = (normal(item) for item in listed(pair))
        judged = first not in bad and then not in bad
        if judged and places.index(put[first]) >= places.index(put[then]):
            bad |= {first, then}
    found: list[Data] = []
    for line in lines:
        name = normal(line["id"])
        state = "empty" if not put[name] else "wrong" if name in bad else "right"
        hint, why = (line.get("hint", ""), line.get("why", "")) if state == "wrong" else ("", "")
        found.append(verdict(str(line["id"]), state, hint, why))
    return found


def check_task(task: Data, answers: Data) -> Data:
    """Judge the answers of an exercise in one language (`localize`)."""
    if task["kind"] == "examples":
        found = check_examples(task, answers)
    else:
        lines = map(mapping, listed(task["lines"]))
        given = {normal(key): value for key, value in answers.items()}
        if task["kind"] == "order" and task.get("before"):
            found = check_order(task, given)
        else:
            found = [check_line(line, given.get(normal(line["id"]))) for line in lines]
    return {"passed": all(line["state"] == "right" for line in found), "lines": found}


def localize(value: object, lang: str, languages: list[str]) -> object:
    """Return the task with each `{uk: ..., en: ...}` replaced by the text of one language."""
    if isinstance(value, list):
        return [localize(item, lang, languages) for item in cast("list[object]", value)]
    if not isinstance(value, dict):
        return value
    found = mapping(cast("object", value))
    if found and set(found) <= set(languages):
        return localize(found.get(lang, ""), lang, languages)
    return {key: localize(item, lang, languages) for key, item in found.items()}


def read_task(content: bytes) -> Data:
    """Return a task file; an empty mapping when it cannot be read."""
    try:
        return mapping(cast("object", yaml.safe_load(content.decode("utf-8"))))
    except UNREADABLE:
        return {}


def task_files(files: dict[str, bytes]) -> list[tuple[int, bytes]]:
    """Return the task files of a block by their number."""
    found = [
        (int(match[1]), content)
        for name, content in files.items()
        if (match := TASK_FILE.match(PurePosixPath(name).as_posix()))
    ]
    return sorted(found)


def per_language(value: object, languages: list[str]) -> bool:
    """Say whether a text stands in every language of the course."""
    found = mapping(value)
    return all(isinstance(found.get(lang), str) and found[lang] for lang in languages)


def line_problems(task: Data, line: Data, where: str, languages: list[str]) -> list[str]:
    """Return what is wrong with one line of a task."""
    problems = [
        f"{where}: {key} needs a text in {', '.join(languages)}"
        for key in ("text", "hint", "why")
        if not per_language(line.get(key), languages)
    ]
    texts = mapping(line.get("text")).values()
    if any(str(text).startswith(("```", "|")) for text in texts):
        problems.append(f"{where}: text starts with a sentence, it names the field")
    accepted = {normal(item) for item in listed(line.get("answer"))}
    if not accepted:
        return [*problems, f"{where}: no answer"]
    if task.get("kind") == "text":
        return problems
    options = listed(line.get("options", task.get("options")))
    known = {normal(mapping(option).get("id", "")) for option in options}
    used = accepted | {normal(item) for item in listed(line.get("also"))}
    used |= {normal(key) for key in mapping(line.get("wrong"))}
    problems += [
        f"{where}: {item} is not an option"
        + (" (quote yes, no, on and off in YAML)" if item in {"true", "false"} else "")
        for item in sorted(used - known)
    ]
    problems += [
        f"{where}: an option needs an id and a text in {', '.join(languages)}"
        for option in map(mapping, listed(line.get("options")))
        if not (option.get("id") and per_language(option.get("text"), languages))
    ]
    return problems


def one_task_problems(task: Data, where: str, languages: list[str]) -> list[str]:
    """Return what is wrong with a task; changing data is walked over many start numbers."""
    if task.get("format") != FORMAT:
        return [f"{where}: cannot be read, or format is not {FORMAT}"]
    if task.get("data"):
        try:
            made = make(task, 1) | {"data": None}
            return one_task_problems(made, where, languages) or walk_problems(task, where)
        except (KeyError, IndexError, TypeError, ValueError) as error:
            return [f"{where}: a rule of data, calc or keep cannot be used ({error!r})"]
    kind = task.get("kind")
    if kind not in KINDS:
        return [f"{where}: kind is one of {', '.join(KINDS)}"]
    problems = [
        f"{where}: {key} needs a text in {', '.join(languages)}"
        for key in ("title", "prompt")
        if not per_language(task.get(key), languages)
    ]
    if kind == "examples":
        needs = [mapping(need) for need in listed(task.get("catch"))]
        if not (isinstance(task.get("rows"), int) and listed(task.get("rule")) and needs):
            problems.append(f"{where}: examples need rows, rule and catch")
        return problems + [
            f"{where}: a catch needs from, to, hint and why"
            for need in needs
            if not (
                isinstance(need.get("from"), int)
                and isinstance(need.get("to"), int)
                and per_language(need.get("hint"), languages)
                and per_language(need.get("why"), languages)
            )
        ]
    lines = [mapping(line) for line in listed(task.get("lines"))]
    names = [normal(line.get("id", "")) for line in lines]
    if not lines or "" in names or len(set(names)) != len(names):
        problems.append(f"{where}: lines, each with its own id")
    for name, line in zip(names, lines, strict=True):
        problems += line_problems(task, line, f"{where}: line {name}", languages)
    if task.get("before") and not problems:
        problems += before_problems(task, names, where)
    return problems


def before_problems(task: Data, names: list[str], where: str) -> list[str]:
    """Return what is wrong with `before`; the answers of the file must be one right order."""
    pairs = [[normal(item) for item in listed(pair)] for pair in listed(task["before"])]
    if task.get("kind") != "order" or any(
        len(p) != PAIR or not set(p) <= set(names) for p in pairs
    ):
        return [f"{where}: before is a list of [first, then] line ids of an order task"]
    given = {
        normal(mapping(line)["id"]): listed(mapping(line)["answer"])[0]
        for line in listed(task["lines"])
    }
    if any(line["state"] != "right" for line in check_order(task, given)):
        return [f"{where}: the answers of the lines do not keep before"]
    return []


def task_problems(block: str, files: dict[str, bytes], languages: list[str]) -> list[str]:
    """Return what `check` refuses in the task files of a block."""
    return [
        problem
        for number, content in task_files(files)
        for problem in one_task_problems(
            read_task(content), f"{block}/task-{number}.yaml", languages
        )
    ]


def static_lines(task: Data) -> str:
    """Return the lines as a plain list: the page without a script."""
    items = [
        f"<li>{blocks_html(str(mapping(x).get('text', '')))}</li>"
        for x in listed(task.get("lines"))
    ]
    return f"<ul>{''.join(items)}</ul>" if items else ""


def tasks_section(
    block: str, files: dict[str, bytes], reading: tuple[str, list[str]], up: str
) -> str:
    """Return the exercises of a block that are answered on its page."""
    lang, languages = reading
    say = words("tasks", lang)
    parts: list[str] = []
    for number, content in task_files(files):
        source = read_task(content)
        if one_task_problems(source, block, languages):
            continue
        task = mapping(localize(source, lang, languages))
        task |= {"key": f"{block}/{number}", "say": say}
        data = json.dumps(task, ensure_ascii=False).replace("<", "\\u003c")
        task = make(task, 1)
        title = sentence_html(say["exercise"].format(number=number, title=task["title"]))
        parts.append(
            SECTION.format(
                number=number,
                title=title,
                prompt=blocks_html(str(task["prompt"])),
                lines=static_lines(task),
                noscript=html.escape(say["noscript"]),
                data=data,
            )
        )
    if parts:
        parts.append(f'<script src="{up}course_tasks.js" defer></script>')
    return "".join(parts)


def run_task(root: Path, ref: str, lang: str, answers: str, *, told: tuple[bool, int]) -> int:
    """Check the answers of `<block>/<number>` from a YAML or JSON file; print the verdict."""
    why, start = told[0], walked(told[1])
    block, _, number = ref.partition("/")
    path = root / "blocks" / block / f"task-{number}.yaml"
    course = mapping(cast("object", yaml.safe_load((root / "course.yaml").read_text("utf-8"))))
    languages = [str(item) for item in listed(course.get("languages"))]
    lang = lang or str(course.get("language"))
    if lang not in languages or not path.is_file():
        print(f"task: no {path.relative_to(root)} or no language {lang}", file=sys.stderr)
        return 2
    source = read_task(path.read_bytes())
    if problems := one_task_problems(source, ref, languages):
        print("\n".join(problems), file=sys.stderr)
        return 2
    task = mapping(localize(source, lang, languages))
    say = words("tasks", lang)
    if task.get("data"):
        values = ", ".join(
            f"{name}={shown(value)}"
            for name, value in values_of(task, start).items()
            if name in mapping(task["data"])
        )
        print(say["number"].format(start=start, values=values))
        task = make(task, start)
        print(task["prompt"])
    given = read_task(Path(answers).read_bytes())
    result = check_task(task, given)
    for line in map(mapping, listed(result["lines"])):
        print(f"{line['id']}: {say[str(line['state'])]}")
        if line["hint"]:
            print(f"  {say['hint']} {line['hint']}")
        if (why or line.get("own")) and line["why"]:
            print(f"  {say['why']} {line['why']}")
    print(say["passed"] if result["passed"] else say["not_yet"])
    if source.get("data") and not result["passed"]:
        command = (
            f"uv run --script tools/course.py task {ref} --start {start}"
            f" --answers {shlex.quote(answers)} --lang {lang}"
        )
        print(say["command"].format(command=command))
    return 0 if result["passed"] else 1
