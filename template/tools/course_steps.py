"""`blocks/<id>/explainer.yaml` (format `explainer/1`): the refusals of `check` and the page part.

An explainer is a program that the learner steps through: each step marks a line of the code and
draws boxes for the stack and the heap. The page holds every step as a figure with its sentence, one
under another: that is the page without a script. `course_steps.js` folds them into one place.
"""

from __future__ import annotations

import html
from typing import TYPE_CHECKING, NamedTuple, cast

import yaml
from course_map import words
from course_quiz import entry, identifier, listed, number, repeated, texts, twice_keys

if TYPE_CHECKING:
    from collections.abc import Callable

# The explainer of a block.
STEPS_FILE = "explainer.yaml"
FORMAT = "explainer/1"
# The pictures that the page can draw.
PICTURES = ("boxes",)
FILE_KEYS = {"format", "picture", "title", "choose", "cases"}
CASE_KEYS = {"id", "name", "code", "steps"}
STEP_KEYS = {"line", "say", "stack", "heap", "error", "ask"}
STACK_KEYS = {"name", "value", "to", "state"}
HEAP_KEYS = {"id", "value"}
ASK_KEYS = {"text", "correct"}
# What a name on the stack may do; each has its words in the word files.
STATES = ("owns", "borrows", "lent", "locked", "moved", "dropped")
FEWEST_STEPS = 2
CHOICES = range(2, 5)


class Name(NamedTuple):
    """A box of the stack."""

    name: str
    value: str
    # The id of a heap box, or the name of another stack box.
    to: str
    state: str


class Cell(NamedTuple):
    """A box of the heap."""

    id: str
    value: str


class Option(NamedTuple):
    """One answer to "what happens now?"."""

    text: dict[str, str]
    correct: bool


class Step(NamedTuple):
    """The state after, or at, one line."""

    line: int
    say: dict[str, str]
    stack: list[Name]
    heap: list[Cell]
    # What the compiler prints.
    error: str
    ask: list[Option]


class Case(NamedTuple):
    """One variant of the program."""

    id: str
    name: dict[str, str]
    code: str
    steps: list[Step]


class Explainer(NamedTuple):
    """An explainer file without problems."""

    title: dict[str, str]
    # What the learner chooses between the cases; empty with one case.
    choose: dict[str, str]
    cases: list[Case]


def plain(values: dict[str, object], key: str, where: str, problems: list[str]) -> str:
    """Return a text that is the same in every language, or "" when it is left out."""
    value = values.get(key)
    if value is None:
        return ""
    if not (isinstance(value, str) and value.strip()):
        problems.append(f"{where}: {key} is not a text")
        return ""
    return value


def needed(values: dict[str, object], key: str, where: str, problems: list[str]) -> str:
    """Return a plain text that must stand there."""
    if values.get(key) is None:
        problems.append(f"{where}: no {key}")
    return plain(values, key, where, problems)


def items(values: dict[str, object], key: str, where: str, problems: list[str]) -> list[object]:
    """Return a list that may be left out."""
    if values.get(key) is not None and not isinstance(values[key], list):
        problems.append(f"{where}: {key} is not a list")
    return listed(values.get(key))


def parse_name(value: object, where: str, problems: list[str]) -> Name:
    """Read a box of the stack."""
    values = entry(value, where, STACK_KEYS, problems)
    state = values.get("state", STATES[0])
    if state not in STATES:
        problems.append(f"{where}: unknown state {state} (known: {', '.join(STATES)})")
        state = STATES[0]
    return Name(
        needed(values, "name", where, problems),
        plain(values, "value", where, problems),
        plain(values, "to", where, problems),
        cast("str", state),
    )


def parse_cell(value: object, where: str, problems: list[str]) -> Cell:
    """Read a box of the heap."""
    values = entry(value, where, HEAP_KEYS, problems)
    return Cell(needed(values, "id", where, problems), needed(values, "value", where, problems))


def parse_ask(
    values: dict[str, object], where: str, languages: list[str], problems: list[str]
) -> list[Option]:
    """Read the answers of "what happens now?"; a step may have none."""
    options: list[Option] = []
    for at, item in enumerate(items(values, "ask", where, problems), 1):
        place = f"{where}: ask {at}"
        found = entry(item, place, ASK_KEYS, problems)
        correct = found.get("correct", False)
        if not isinstance(correct, bool):
            problems.append(f"{place}: correct is true or false")
        options.append(Option(texts(found, "text", place, languages, problems), correct is True))
    if "ask" in values:
        if len(options) not in CHOICES:
            problems.append(f"{where}: ask has {CHOICES.start} to {CHOICES.stop - 1} answers")
        elif sum(option.correct for option in options) != 1:
            problems.append(f"{where}: ask has one correct answer, not more or fewer")
    return options


def parse_step(
    value: object, where: str, lines: int, languages: list[str], problems: list[str]
) -> Step:
    """Read one step of a code of `lines` lines."""
    values = entry(value, where, STEP_KEYS, problems)
    line = values.get("line")
    if not number(line) or cast("int", line) > lines:
        problems.append(f"{where}: the code has no line {line}")
    stack = [
        parse_name(item, f"{where}: stack {at}", problems)
        for at, item in enumerate(items(values, "stack", where, problems), 1)
    ]
    heap = [
        parse_cell(item, f"{where}: heap {at}", problems)
        for at, item in enumerate(items(values, "heap", where, problems), 1)
    ]
    names, cells = [one.name for one in stack], [one.id for one in heap]
    problems += [f"{where}: the name {twice} stands twice" for twice in repeated(names)]
    problems += [f"{where}: the heap id {twice} stands twice" for twice in repeated(cells)]
    problems += [
        f"{where}: {one.name} points to {one.to}, which the step does not have"
        for one in stack
        if one.to and one.to not in {*names, *cells}
    ]
    return Step(
        cast("int", line),
        texts(values, "say", where, languages, problems),
        stack,
        heap,
        plain(values, "error", where, problems),
        parse_ask(values, where, languages, problems),
    )


def parse_case(value: object, place: str, languages: list[str], problems: list[str]) -> Case:
    """Read one case."""
    values = entry(value, place, CASE_KEYS, problems)
    name = values.get("id")
    where = name if isinstance(name, str) else place
    code = needed(values, "code", where, problems).rstrip("\n")
    steps = [
        parse_step(item, f"{where}: step {at}", len(code.split("\n")), languages, problems)
        for at, item in enumerate(listed(values.get("steps")), 1)
    ]
    if len(steps) < FEWEST_STEPS:
        problems.append(f"{where}: fewer than {FEWEST_STEPS} steps")
    return Case(
        identifier(values, where, problems),
        texts(values, "name", where, languages, problems),
        code,
        steps,
    )


def parse_explainer(content: bytes, languages: list[str]) -> tuple[Explainer | None, list[str]]:
    """Read an explainer file; return it, or None with what is wrong in it."""
    try:
        document = content.decode("utf-8")
        loaded = cast("object", yaml.safe_load(document))
        twice = twice_keys(yaml.compose(document, yaml.SafeLoader))
    # ValueError: also an impossible date, and text that is not UTF-8.
    except (ValueError, yaml.YAMLError, RecursionError) as error:
        return None, [f"not YAML: {' '.join(str(error).split())}"]
    problems = [f"{key} stands twice" for key in twice]
    values = entry(loaded, "file", FILE_KEYS, problems)
    if values.get("format") != FORMAT:
        return None, [f"expected `format: {FORMAT}`, got {values.get('format')!r}"]
    if values.get("picture") not in PICTURES:
        known = ", ".join(PICTURES)
        problems.append(f"unknown picture {values.get('picture')} (known: {known})")
    cases = [
        parse_case(item, f"case {at}", languages, problems)
        for at, item in enumerate(listed(values.get("cases")), 1)
    ]
    if not cases:
        problems.append("no cases")
    problems += [
        f"two cases have the id {twice}" for twice in repeated([case.id for case in cases])
    ]
    title = texts(values, "title", "file", languages, problems)
    several = len(cases) > 1 or "choose" in values
    choose = texts(values, "choose", "file", languages, problems) if several else {}
    return (None if problems else Explainer(title, choose, cases)), problems


def steps_problems(name: str, files: dict[str, bytes], languages: list[str]) -> list[str]:
    """Return what is wrong in the explainer of a block, if it has one."""
    if STEPS_FILE not in files:
        return []
    _, problems = parse_explainer(files[STEPS_FILE], languages)
    return [f"{name}/{STEPS_FILE}: {problem}" for problem in problems]


def code_figure(code: str, marked: int) -> str:
    """Return the code with one line marked."""
    lines = [
        f"<mark>{html.escape(line) or ' '}</mark>" if at == marked else html.escape(line)
        for at, line in enumerate(code.split("\n"), 1)
    ]
    return f'<pre class="code" tabindex="0"><code>{chr(10).join(lines)}</code></pre>'


def stack_box(one: Name, say: dict[str, str]) -> str:
    """Return a name of the stack; the spaces between the parts are read aloud."""
    parts = [f"<code>{html.escape(one.name)}</code>"]
    if one.value:
        parts.append(f"<code>{html.escape(one.value)}</code>")
    if one.to:
        parts.append(f'<span class="to">→ <code>{html.escape(one.to)}</code></span>')
    parts.append(f'<span class="state">{html.escape(say[one.state])}</span>')
    return f'<li data-state="{one.state}">{" ".join(parts)}</li>'


def boxes(step: Step, say: dict[str, str]) -> str:
    """Return the stack and the heap of a step."""
    stack = "".join(stack_box(one, say) for one in step.stack)
    heap = "".join(
        f"<li><code>{html.escape(one.id)}</code> <code>{html.escape(one.value)}</code></li>"
        for one in step.heap
    )
    columns = [
        f'<div class="{kind}"><p>{html.escape(say[kind])}</p>'
        + (f"<ul>{found}</ul>" if found else f'<p class="none">{html.escape(say["empty"])}</p>')
        + "</div>"
        for kind, found in (("stack", stack), ("heap", heap))
    ]
    return f'<div class="boxes">{"".join(columns)}</div>'


def step_item(
    case: Case, at: int, lang: str, line: Callable[[str], str], say: dict[str, str]
) -> str:
    """Return one step: the question before it, if it has one, and its figure with its sentence."""
    step = case.steps[at]
    asked = ""
    if step.ask:
        options = "".join(
            f"<li{' data-correct' if one.correct else ''}>{line(one.text[lang])}</li>"
            for one in step.ask
        )
        # Without the script the state is already on the page: the question stays hidden.
        asked = f'<div class="predict" hidden><ul>{options}</ul></div>\n'
    error = ""
    if step.error:
        printed = html.escape(step.error.rstrip("\n"))
        label = html.escape(say["error"])
        box = f'<pre tabindex="0"><code>{printed}</code></pre>'
        error = f'<div class="error"><p>{label}</p>\n{box}</div>\n'
    position = say["position"].format(number=at + 1, all=len(case.steps))
    where = say["line"].format(number=step.line)
    return (
        f"<li>{asked}<figure>\n{code_figure(case.code, step.line)}\n{boxes(step, say)}\n{error}"
        f"<figcaption><strong>{html.escape(position)}.</strong> {html.escape(where)}. "
        f"{line(step.say[lang])}</figcaption>\n</figure></li>"
    )


def steps_section(explainer: Explainer, lang: str, line: Callable[[str], str]) -> str:
    """Return the explainer of a block page."""
    say = words("steps", lang)
    spoken = ("back", "next", "step", "position", "ask", "show", "right", "wrong", "none")
    data = " ".join(f'data-{key}="{html.escape(say[key])}"' for key in spoken)
    found: list[str] = []
    for case in explainer.cases:
        steps = "\n".join(step_item(case, at, lang, line, say) for at in range(len(case.steps)))
        head = f'<div class="case" data-id="{case.id}">\n<h3>{line(case.name[lang])}</h3>'
        found.append(f'{head}\n<ol class="steps">\n{steps}\n</ol>\n</div>')
    cases = "\n".join(found)
    choose = ""
    if len(explainer.cases) > 1:
        choose = f'<p class="choose" hidden>{line(explainer.choose[lang])}</p>\n'
    return (
        f'<section id="steps" {data}>\n<h2>{line(explainer.title[lang])}</h2>\n'
        f"{choose}{cases}\n</section>\n"
    )


def steps_script(up: str) -> str:
    """Return the script of a page with an explainer."""
    return f'<script src="{up}course_steps.js" defer></script>\n'
