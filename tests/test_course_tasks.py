"""Exercises answered on the page (`task-<n>.yaml`): one verdict in the page and on the command line."""

from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path

import course
import course_blocks
import course_data
import course_number
import course_quiz
import course_slips
import course_tasks
import course_translations
import pytest
import yaml
from test_course_links import block, manifest, write_course

TOOLS = Path(__file__).parent.parent / "template" / "tools"
VECTORS = Path(__file__).parent / "vectors" / "tasks.json"
TASK = """format: task/1
kind: sort
title: {uk: "Назва", en: "Title"}
prompt: {uk: "Умова </script>", en: "Prompt </script>"}
options:
  - {id: happened, text: {uk: "Сталося", en: "It happened"}}
  - {id: wish, text: {uk: "Бажання", en: "A wish"}}
lines:
  - id: "1"
    text: {uk: "Речення", en: "Sentence"}
    answer: wish
    hint: {uk: "Підказка", en: "Look at the verb"}
    why: {uk: "Причина", en: "It is about the future"}
"""


def test_the_page_and_the_command_line_give_the_same_verdict() -> None:
    groups = json.loads(VECTORS.read_text(encoding="utf-8"))
    pairs = [(group["task"], case) for group in groups for case in group["cases"]]
    ours = [course_tasks.check_task(task, case["answers"]) for task, case in pairs]
    for (task, case), result in zip(pairs, ours, strict=True):
        states = [line["state"] for line in course_tasks.listed(result["lines"])]  # pyright: ignore[reportIndexIssue, reportUnknownVariableType]
        assert states == case["states"], (task["kind"], case)
    program = (
        "const tasks = require(process.argv[1]);"
        "const given = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "console.log(JSON.stringify(given.map((g) => tasks.check(g[0], g[1]))));"
    )
    done = subprocess.run(
        ["node", "-e", program, str(TOOLS / "course_tasks.js")],
        input=json.dumps([[task, case["answers"]] for task, case in pairs]),
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(done.stdout) == ours


@pytest.fixture
def root(tmp_path: Path) -> Path:
    folder = tmp_path / "demo"
    write_course(folder, manifest("demo", block("one")))
    _ = (folder / "blocks" / "one" / "task-1.yaml").write_text(TASK, "utf-8")
    return folder


def test_the_command_line_gives_a_hint_before_the_reason(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    answers = root / "answers.yaml"
    _ = answers.write_text("1: happened\n", "utf-8")
    command = ["--root", str(root), "task", "one/1", "--answers", str(answers), "--lang", "en"]
    assert course.main(command) == 1
    said = capsys.readouterr().out
    assert "Look at the verb" in said
    assert "future" not in said
    assert course.main([*command, "--why"]) == 1
    assert "future" in capsys.readouterr().out
    _ = answers.write_text("1: WISH\n", "utf-8")
    assert course.main(command) == 0


def test_the_page_holds_the_task_as_data(root: Path) -> None:
    assert course.main(["--root", str(root), "site"]) == 0
    page = (root / "build/site/blocks/one/en.html").read_text("utf-8")
    assert "course_tasks.js" in page
    assert "course_tasks.css" in page
    assert "Prompt &lt;/script&gt;" in page
    data = page.split('<script type="application/json">')[1].split("</script>")[0]
    assert json.loads(data)["lines"][0]["why"] == "It is about the future"
    assert (root / "build/site/course_tasks.js").is_file()


def test_a_task_without_a_reason_is_refused() -> None:
    broken = TASK.replace('    why: {uk: "Причина", en: "It is about the future"}\n', "")
    problems = course_tasks.task_problems("one", {"task-1.yaml": broken.encode()}, ["uk", "en"])
    assert any("why" in problem for problem in problems)
    unknown = TASK.replace("answer: wish", "answer: guess")
    problems = course_tasks.task_problems("one", {"task-1.yaml": unknown.encode()}, ["uk", "en"])
    assert any("not an option" in problem for problem in problems)


def test_a_typing_slip_names_the_line(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    one = root / "blocks" / "one"
    _ = (one / "ex_slip_exercise.py").write_text(
        'def f() -> list[int]:\n    """Exercise 1. A list."""\n    return [1, 2\n', "utf-8"
    )
    assert course.main(["--root", str(root), "check", "one", "--lang", "en"]) == 1
    assert "blocks/one/ex_slip_exercise.py:3: " in capsys.readouterr().out


def test_a_block_answered_on_its_page_says_so(root: Path) -> None:
    with pytest.raises(SystemExit, match="on the page"):
        _ = course.main(["--root", str(root), "check", "one", "--lang", "en"])


def test_a_task_needs_every_language_of_the_course() -> None:
    files = {"task-1.yaml": TASK.encode()}
    assert not course_tasks.task_problems("one", files, ["uk", "en"])
    found = course_tasks.task_problems("one", files, ["uk", "en", "ru"])
    assert "one/task-1.yaml: title needs a text in uk, en, ru" in found


def test_the_tool_has_words_for_tasks_in_every_language_it_knows() -> None:
    files = {"task-1.yaml": TASK.replace("en: ", "ru: ").encode()}
    page = course_tasks.tasks_section("one", files, ("ru", ["uk", "ru"]), "")
    assert "Задание 1: Title" in page


def test_words_in_backticks_are_code_in_a_task() -> None:
    files = {"task-1.yaml": TASK.replace('"Prompt </script>"', '"Use `print`"').encode()}
    page = course_tasks.tasks_section("one", files, ("en", ["uk", "en"]), "")
    assert "<p>Use <code>print</code></p>" in page


def test_a_changed_task_makes_its_translation_old(root: Path) -> None:
    data = course.load(root)
    _ = course_translations.record_translation(root, data, "en", ["one"])
    assert course_translations.translation_problems(root, data)[1] == [
        "course.yaml: the en texts are not recorded as made from the uk ones; compare, then run "
        "`translated en course.yaml`"
    ]
    file = root / "blocks" / "one" / "task-1.yaml"
    _ = file.write_text(file.read_text("utf-8").replace("Речення", "Інше речення"), "utf-8")
    assert "task-1.yaml: the en texts are older than the uk ones" in str(
        course_translations.translation_problems(root, data)[1]
    )


PILOTS = sorted((Path(__file__).parent / "examples" / "tasks").glob("*.yaml"))


@pytest.mark.parametrize("pilot", PILOTS, ids=lambda path: path.stem)
def test_changing_data_is_walked_and_the_page_makes_the_same_task(pilot: Path) -> None:
    content = pilot.read_bytes()
    assert course_tasks.task_problems("one", {"task-1.yaml": content}, ["uk", "en"]) == []
    starts = range(1, course_data.STARTS + 1)  # every start number that can be given
    for lang in ("uk", "en"):
        source = course_tasks.mapping(
            course_tasks.localize(course_tasks.read_task(content), lang, ["uk", "en"])
        )
        program = (
            "const tasks = require(process.argv[1]);"
            "const given = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
            "console.log(JSON.stringify(given.starts.map((s) =>"
            " [tasks.valuesOf(given.task, s), tasks.make(given.task, s)])));"
        )
        done = subprocess.run(
            ["node", "-e", program, str(TOOLS / "course_tasks.js")],
            input=json.dumps({"task": source, "starts": list(starts)}),
            check=True,
            capture_output=True,
            text=True,
        )
        assert json.loads(done.stdout) == [
            [course_data.values_of(source, start), course_data.make(source, start)]
            for start in starts
        ]


def test_the_generator_is_that_of_the_quiz() -> None:
    program = (
        "const quiz = require(process.argv[1]);"
        "console.log(JSON.stringify(quiz.order(7, 'x', [false, false, false, false, false])));"
    )
    done = subprocess.run(
        ["node", "-e", program, str(TOOLS / "course_quiz.js")],
        check=True,
        capture_output=True,
        text=True,
    )
    number = course_data.generator(course_data.first_hash("7:x"))
    mixed = list(range(5))
    for last in range(4, 0, -1):
        other = course_data.below(number, last + 1)
        mixed[last], mixed[other] = mixed[other], mixed[last]
    assert json.loads(done.stdout) == mixed


@pytest.mark.parametrize(
    ("change", "said"),
    [
        (("count: 5", "count: 4"), "no single answer"),
        (("to: 40", "to: 14"), "different tasks"),
        (("calc:", "keep:\n  - {value: middle, max: 20}\ncalc:"), "leaves its limits"),
    ],
)
def test_a_rule_that_gives_a_bad_task_is_refused(change: tuple[str, str], said: str) -> None:
    pilot = next(path for path in PILOTS if path.stem == "data-median")
    broken = pilot.read_text("utf-8").replace(*change)
    if "count: 5" in change:
        broken = broken.replace("to: 40", "to: 90")
    problems = course_tasks.task_problems("one", {"task-1.yaml": broken.encode()}, ["uk", "en"])
    assert any(said in problem for problem in problems), problems


ORDER: course_tasks.Data = {
    "kind": "order",
    "options": [{"id": "1"}, {"id": "2"}, {"id": "3"}],
    "before": [["a", "c"], ["b", "c"]],
    "lines": [
        {"id": "a", "answer": "1"},
        {"id": "b", "answer": "2"},
        {"id": "c", "answer": "3", "hint": "h", "why": "w"},
    ],
}
BLOCKS = "Ask `this`:\n\n```sql\nSELECT a || b;\n\nFROM t\n```\n| a | b \\| c |\n|---|---|\n| `1` | <2> |\n"


@pytest.mark.parametrize(
    ("answers", "passed"),
    [
        ({"a": "1", "b": "2", "c": "3"}, True),
        ({"a": "2", "b": "1", "c": "3"}, True),
        ({"a": "1", "b": "3", "c": "2"}, False),
        ({"a": "1", "b": "1", "c": "3"}, False),
    ],
)
def test_before_accepts_each_order_that_keeps_it(answers: dict[str, str], passed: bool) -> None:
    program = (
        "const tasks = require(process.argv[1]);"
        "const given = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "console.log(JSON.stringify(tasks.check(given.task, given.answers)));"
    )
    done = subprocess.run(
        ["node", "-e", program, str(TOOLS / "course_tasks.js")],
        input=json.dumps({"task": ORDER, "answers": answers}),
        check=True,
        capture_output=True,
        text=True,
    )
    result = course_tasks.check_task(ORDER, dict(answers))
    assert json.loads(done.stdout) == result
    assert result["passed"] is passed


def test_an_empty_before_judges_the_answers_in_both() -> None:
    program = (
        "const tasks = require(process.argv[1]);"
        "const given = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "console.log(JSON.stringify(tasks.check(given.task, given.answers)));"
    )
    task, answers = ORDER | {"before": []}, {"a": "2", "b": "1", "c": "3"}
    done = subprocess.run(
        ["node", "-e", program, str(TOOLS / "course_tasks.js")],
        input=json.dumps({"task": task, "answers": answers}),
        check=True,
        capture_output=True,
        text=True,
    )
    result = course_tasks.check_task(task, dict(answers))
    assert json.loads(done.stdout) == result
    assert result["passed"] is False


def test_code_and_tables_are_kept_and_escaped() -> None:
    made = course_blocks.blocks_html(BLOCKS)
    assert made == (
        "<p>Ask <code>this</code>:</p><pre><code>SELECT a || b;\n\nFROM t\n</code></pre>"
        "<table><tr><th>a</th><th>b | c</th></tr><tr><td><code>1</code></td><td>&lt;2&gt;</td></tr></table>"
    )


NUMBERED: course_tasks.Data = {
    "kind": "text",
    "lines": [
        {
            "id": "a",
            "answer": "300",
            "number": {"unit": ["Вт·год", "Wh"], "wrong_unit": "unit"},
            "hint": "h",
            "why": "w",
        }
    ],
}


@pytest.mark.parametrize(
    ("typed", "state"),
    [
        (" 300 ", "right"),
        ("300,0", "right"),
        ("300 Вт·год", "right"),
        ("300wh.", "right"),
        ("300 kW", "wrong"),
        ("301", "wrong"),
        ("three", "wrong"),
        ("  ", "empty"),
    ],
)
def test_a_typed_number_takes_each_sensible_spelling(typed: str, state: str) -> None:
    program = (
        "const tasks = require(process.argv[1]);"
        "const given = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "console.log(JSON.stringify(tasks.check(given.task, given.answers)));"
    )
    done = subprocess.run(
        ["node", "-e", program, str(TOOLS / "course_tasks.js")],
        input=json.dumps({"task": NUMBERED, "answers": {"a": typed}}),
        check=True,
        capture_output=True,
        text=True,
    )
    result = course_tasks.check_task(NUMBERED, {"a": typed})
    assert json.loads(done.stdout) == result
    assert course_tasks.mapping(course_tasks.listed(result["lines"])[0])["state"] == state


@pytest.mark.parametrize(
    ("line", "key"),
    [
        ("total = 1,5", "slip_comma"),
        ("energy = 200 Wh", "slip_unit"),
        ("name = “lamp”", "slip_quotes"),
        ("energy = 40 x 5", "slip_times"),
        ("energy = 40 * 5  # 2 x 20 Wh", ""),
        ('name = "2 x 4"', ""),
        ("point = (1, 5)", ""),
    ],
)
def test_a_typing_slip_is_named(line: str, key: str) -> None:
    text = line + "\n"
    unread = course_slips.unreadable(text)
    if unread:
        kinds = [one.kind for one in unread.slips]
    else:
        comma = course_slips.decimal_comma(text)
        kinds = [comma[1].kind] if comma else []
    assert kinds == ([key.removeprefix("slip_")] if key else [])


NUMBER_QUIZ = """format: quiz/1
questions:
  - id: energy
    type: number
    prompt: {en: How much}
    answer: 300
    unit: ["Вт·год", "Wh"]
    why: {en: because}
    traps:
      - {answer: 3000, why: {en: a zero too many}}
"""


def test_a_quiz_takes_a_typed_number() -> None:
    quiz, problems = course_quiz.parse_quiz(NUMBER_QUIZ.encode(), ["en"])
    assert problems == []
    assert quiz is not None
    assert (quiz.questions[0].output, quiz.questions[0].unit) == ("300", ("Вт·год", "Wh"))
    typed = ["300,0", " 300 Wh", "1 000,5", "x"]
    program = (
        "const kinds = require(process.argv[1]);"
        "const given = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "console.log(JSON.stringify(given.map(kinds.quantity)));"
    )
    done = subprocess.run(
        ["node", "-e", program, str(TOOLS / "course_kinds.js")],
        input=json.dumps(typed),
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(done.stdout) == [list(course_number.quantity(item)) for item in typed]
    broken = NUMBER_QUIZ.replace("answer: 300\n", "answer: three\n")
    assert any("is a number" in item for item in course_quiz.parse_quiz(broken.encode(), ["en"])[1])


@pytest.mark.parametrize(
    ("answer", "typed", "state"),
    [
        (1500, "1,500", "right"),
        (1.5, "1,500", "right"),
        (1500, "1,500 Wh", "right"),
        (-5, "\u22125", "right"),
        (1500, "1,5", "wrong"),
        (500, "0,500", "wrong"),
    ],
)
def test_a_comma_of_thousands_and_a_real_minus(answer: float, typed: str, state: str) -> None:
    task = NUMBERED | {"lines": [{"id": "a", "number": {"unit": "Wh"}, "answer": answer}]}
    result = course_tasks.check_task(task, {"a": typed})
    assert course_tasks.mapping(course_tasks.listed(result["lines"])[0])["state"] == state
    program = (
        "const tasks = require(process.argv[1]);"
        "const given = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "console.log(JSON.stringify(tasks.check(given[0], given[1])));"
    )
    done = subprocess.run(
        ["node", "-e", program, str(TOOLS / "course_tasks.js")],
        input=json.dumps([task, {"a": typed}]),
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(done.stdout) == result


def test_a_quiz_page_reads_thousands_as_the_task_does() -> None:
    program = (
        "const kinds = require(process.argv[1]);"
        "console.log(JSON.stringify(['1,500', '\u22125', '0,500'].map(kinds.readings)));"
    )
    done = subprocess.run(
        ["node", "-e", program, str(TOOLS / "course_kinds.js")],
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(done.stdout) == [[1.5, 1500], [-5], [0.5]]


@pytest.mark.parametrize("asked", [1, 1000, 1001, 73214, 100000, 0])
def test_no_start_is_outside_of_what_check_walks(asked: int) -> None:
    start = course_data.walked(asked)
    assert 1 <= start <= course_data.STARTS
    if 1 <= asked <= course_data.STARTS:
        assert start == asked
    program = (
        "const tasks = require(process.argv[1]);"
        "console.log(tasks.walked(Number(process.argv[2])));"
    )
    done = subprocess.run(
        ["node", "-e", program, str(TOOLS / "course_tasks.js"), str(asked)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert int(done.stdout) == start
    assert "% 100000" not in (TOOLS / "course_tasks.js").read_text("utf-8")


def test_the_example_of_changing_data_in_the_docs_passes() -> None:
    docs = (TOOLS.parent / "docs" / "tasks.md").read_text("utf-8")
    example = docs.split("## Changing data")[1].split("```yaml\n")[1].split("```")[0]
    changing = yaml.safe_load(example.replace(", ...}", "}")) | {"kind": "text"}
    assert course_data.walk_problems(changing, "docs") == []


CHANGING = """format: task/1
kind: text
title: {uk: "Назва", en: "Title"}
prompt: {uk: "{times}", en: "{times}"}
data:
  times: {count: 5, from: 10, to: 40}
calc:
  middle: {op: median, of: times}
lines:
  - id: median
    text: {uk: "Медіана?", en: "The median?"}
    answer: ["{middle}"]
    hint: {uk: "Підказка", en: "Sort them"}
    why: {uk: "Причина", en: "The third one"}
"""


def test_a_failed_try_on_the_command_line_says_how_to_repeat_it(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = (root / "blocks" / "one" / "task-1.yaml").write_text(CHANGING, "utf-8")
    answers = root / "my answers.yaml"
    _ = answers.write_text("median: 0\n", "utf-8")
    command = ["--root", str(root), "task", "one/1", "--answers", str(answers), "--lang", "en"]
    assert course.main([*command, "--start", "1007"]) == 1
    failed = capsys.readouterr().out
    again = failed.split("repeat exactly this task: ")[1].splitlines()[0]
    words = shlex.split(again)
    assert words[words.index("--start") + 1] == "7"
    assert course.main(["--root", str(root), *words[words.index("task") :]]) == 1
    assert capsys.readouterr().out == failed
    values = course_data.values_of(course_tasks.read_task(CHANGING.encode()), 7)
    assert f"times={course_data.shown(values['times'])}" in failed
    _ = answers.write_text(f"median: {values['middle']}\n", "utf-8")
    assert course.main([*command, "--start", "7"]) == 0
    assert "repeat exactly" not in capsys.readouterr().out


TWO_ALIKE = """format: task/1
kind: choose
title: {uk: "Назва", en: "Title"}
prompt: {uk: "{a} {b}", en: "{a} {b}"}
data:
  a: {from: 1, to: 9}
  b: {from: 1, to: 9}
options:
  - {id: first, text: {uk: "{a}", en: "{a}"}}
  - {id: second, text: {uk: "{b}", en: "{b}"}}
lines:
  - id: "1"
    text: {uk: "Яке?", en: "Which?"}
    answer: first
    hint: {uk: "Підказка", en: "Look"}
    why: {uk: "Причина", en: "Because"}
"""


@pytest.mark.parametrize(
    ("source", "said"),
    [
        (TWO_ALIKE, "two options read the same"),
        (CHANGING.replace('["{middle}"]', '["{midle}"]'), "{midle} is not a value"),
    ],
)
def test_a_start_number_with_two_right_looking_answers_or_a_blank_is_refused(
    source: str, said: str
) -> None:
    problems = course_tasks.task_problems("one", {"task-1.yaml": source.encode()}, ["uk", "en"])
    assert any(said in problem for problem in problems), problems
