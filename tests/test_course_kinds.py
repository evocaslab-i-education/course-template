"""The question types `output`, `line`, `order` and `open`, and the converter of an old self-check."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course
import course_check
import course_mcp_tools
import course_quiz
import course_site
from test_course_quiz import QUIZ, make, quiz_errors

KINDS = """  - id: what-prints
    type: output
    prompt: {en: "What is printed?", uk: "Що надрукується?"}
    code: |
      println!("a <b>");
      println!("  c");
    answer: |
      a <b>
        c
    why: {en: "Each call ends the line.", uk: "Кожен виклик завершує рядок."}
    traps:
      - answer: "a <b> c"
        why: {en: "Two lines, not one.", uk: "Два рядки, а не один."}
  - id: bad-line
    type: line
    prompt: {en: "Which line fails?", uk: "Який рядок не збереться?"}
    code: |
      let a = String::new();
      let b = a;
      let c = a;
    choices:
      - line: 3
        correct: true
        why: {en: "`a` was moved.", uk: "`a` переміщено."}
      - line: 1
        why: {en: "It only makes a value.", uk: "Лише створює значення."}
      - line: 2
        why: {en: "A move is allowed.", uk: "Переміщати можна."}
  - id: put-in-order
    type: order
    prompt: {en: "Build the loop.", uk: "Складіть цикл."}
    lines:
      - "let mut n = 0;"
      - "while n < 3 {"
      - "    n += 1;"
      - "}"
    extra:
      - text: "n = 3"
        why: {en: "It skips the loop.", uk: "Це оминає цикл."}
    why: {en: "Declare, test, change.", uk: "Оголосити, перевірити, змінити."}
  - id: say-why
    type: open
    prompt: {en: "Why does Rust move?", uk: "Чому Rust переміщує?"}
    answer: {en: "One **owner** frees once.\\n\\n```rust\\ndrop(a);\\n```", uk: "Один **власник** звільняє раз."}
    points:
      - {en: "one owner", uk: "один власник"}
      - {en: "freed once", uk: "звільняється раз"}
"""
ALL = QUIZ + KINDS


def page_of(tmp_path: Path, name: str = "blocks/one/en.html", quiz: str = ALL) -> str:
    out = tmp_path / "site"
    _ = course_site.build_site(make(tmp_path, quiz), out)
    return (out / name).read_text(encoding="utf-8")


def test_every_type_passes_check(tmp_path: Path) -> None:
    assert quiz_errors(make(tmp_path, ALL)) == []


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ('why: {en: "Each call ends the line.", uk: "Кожен виклик завершує рядок."}', "", "what-prints: no why.en"),
        ('why: {en: "Two lines, not one.", uk: "Два рядки, а не один."}', 'why: {en: "x"}', "trap 1: no why.uk"),
        ('answer: "a <b> c"', 'answer: "a <b>  \\n  c  "', "trap 1: the same as the answer"),
        ("    answer: |\n      a <b>\n        c\n", "", "what-prints: no answer"),
        ("      - line: 3\n        correct: true\n", "      - line: 3\n", "bad-line: one line is correct"),
        ("      - line: 2\n", "      - line: 9\n", "the code has no line 9"),
        ("      - line: 2\n", "      - line: 1\n", "bad-line: two choices have the id 1"),
        ('why: {en: "A move is allowed.", uk: "Переміщати можна."}', "", "bad-line: 2: no why.en"),
        ('        why: {en: "It skips the loop.", uk: "Це оминає цикл."}\n', "", "extra 1: no why.en"),
        ('text: "n = 3"', 'text: "}"', "extra 1: also a line of the answer"),
        ('      - "while n < 3 {"\n      - "    n += 1;"\n      - "}"\n', "", "put-in-order: fewer than 2 lines"),
        ('      - {en: "freed once", uk: "звільняється раз"}\n', "", "say-why: 2 to 5 points"),
        ('uk: "один власник"', 'uk: ""', "point 1: no point.uk"),
        ('uk: "Один **власник** звільняє раз."', 'ru: "x"', "say-why: no answer.uk"),
        ('en: "one owner"', 'en: "TODO: a thing a good answer says"', "point.en is still a gap"),
        ("    type: open\n", "    type: open\n    choices: []\n", "say-why: unknown key choices"),
        ("    traps:\n      - answer:", "    traps:\n        answer:", "what-prints: traps is not a list"),
        ('    extra:\n      - text: "n = 3"\n        why: {en: "It skips the loop.", uk: "Це оминає цикл."}\n',
         '    extra: "n = 3"\n', "put-in-order: extra is not a list"),
        ('text: "n = 3"', 'text: "} "', "extra 1: also a line of the answer"),
        ("      a <b>\n        c\n", "      a <b>\n      \tc\n", "what-prints: the answer has a tab"),
        ('answer: "a <b> c"', 'answer: "a <b>\\tc"', "trap 1: the answer has a tab"),
        ("    type: order\n", "    type: sort\n", "put-in-order: unknown type sort"),
    ],
)
def test_check_refuses(tmp_path: Path, old: str, new: str, expected: str) -> None:
    assert old in ALL
    errors = quiz_errors(make(tmp_path, ALL.replace(old, new, 1)))
    assert any(expected in error for error in errors), errors


def test_without_a_script_every_type_is_complete(tmp_path: Path) -> None:
    page = page_of(tmp_path)
    assert '<pre tabindex="0"><code>a &lt;b&gt;\n  c</code></pre>' in page
    assert "Two lines, not one." in page
    assert "Line 3: <code>let c = a;</code>" in page
    assert page.index("Line 1:") < page.index("Line 2:") < page.index("Line 3:")
    assert "3  let c = a;" in page
    pool = page.split('<ul class="pool">')[1].split("</ul>")[0]
    right = page.split('<ol class="right">')[1].split("</ol>")[0]
    assert pool.count("<li>") == 5
    assert right.count("<li>") == 4
    assert pool.index("let mut") != 0 or pool.index("while") > pool.index("n += 1")
    assert "<code>    n += 1;</code>" in right
    assert "It skips the loop." in page
    assert "<strong>owner</strong>" in page
    assert '<ul class="points"><li>one owner</li><li>freed once</li></ul>' in page
    assert "Spaces at the end of a line" in page
    assert "<textarea" not in page
    assert "<script>alert" not in page


def test_the_rarer_types_load_their_own_file_only_where_they_are(tmp_path: Path) -> None:
    page = page_of(tmp_path)
    assert page.index("course_kinds.js") < page.index("course_quiz.js")
    assert "course_kinds.js" in (tmp_path / "site" / "due.en.html").read_text(encoding="utf-8")
    plain = page_of(tmp_path / "plain", quiz=QUIZ)
    assert "course_kinds.js" not in plain
    assert 'data-type="open"' in page


def test_the_converter_leaves_gaps_that_check_refuses(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = make(tmp_path)
    folder = root / "blocks" / "one"
    (folder / "quiz.yaml").unlink()
    for lang, title, answer in (("en", "Why `a`?", "Because.\n\n```rust\nlet a = 1;\n```"), ("uk", "Чому `a`?", "Тому.")):
        text = f"# Self-check\n\nAnswer first.\n\n## {title}\n\nThink.\n\n### Answer\n\n{answer}\n"
        _ = (folder / f"self-check.{lang}.md").write_text(text, encoding="utf-8")
    assert course.main(["--root", str(root), "quiz", "--draft", "one"]) == 0
    assert "1 question" in capsys.readouterr().out
    written = (folder / "quiz.yaml").read_text(encoding="utf-8")
    [question] = yaml.safe_load(written)["questions"]
    assert question["type"] == "open"
    assert question["prompt"] == {"en": "Why `a`?\n\nThink.", "uk": "Чому `a`?\n\nThink."}
    assert question["answer"]["en"] == "Because.\n\n```rust\nlet a = 1;\n```"
    assert "why" not in question
    errors = quiz_errors(root)
    assert any("not a lower-case slug" in error for error in errors)
    assert any("still a gap" in error for error in errors)
    # A second run writes nothing over the work of a person.
    with pytest.raises(SystemExit, match="exists"):
        _ = course.main(["--root", str(root), "quiz", "--draft", "one"])
    filled = written.replace("TODO-1", "why-a").replace("TODO: ", "")
    _ = (folder / "quiz.yaml").write_text(filled, encoding="utf-8")
    assert quiz_errors(root) == []


def test_the_converter_refuses_languages_that_differ(tmp_path: Path) -> None:
    root = make(tmp_path)
    folder = root / "blocks" / "one"
    (folder / "quiz.yaml").unlink()
    _ = (folder / "self-check.en.md").write_text("## A\n\n### Answer\n\nx\n", "utf-8")
    _ = (folder / "self-check.uk.md").write_text("## A\n\n### Відповідь\n\nx\n\n## B\n\n### Відповідь\n\ny\n", "utf-8")
    with pytest.raises(SystemExit, match="differs"):
        _ = course.main(["--root", str(root), "quiz", "--draft", "one"])
    assert not (folder / "quiz.yaml").exists()


def test_a_quiz_stands_for_the_self_check_of_a_ready_block() -> None:
    block = {"id": "one", "kind": "lesson"}
    files = {"quiz.yaml": b"x"}
    lacks = course_check.missing_for_ready(block, files, ["en"])  # pyright: ignore[reportArgumentType]
    assert not any("self-check" in one for one in lacks)
    assert any("hints" in one for one in lacks)


def test_the_scripts_of_the_types_in_node() -> None:
    done = subprocess.run(
        ["node", "--test", str(Path(__file__).with_name("kinds.test.js"))],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr


NUMBER = """  - id: how-much
    type: number
    prompt: {en: "An iron of 1200 W heats for 15 minutes. How much energy?", uk: "Праска на 1200 Вт гріє 15 хвилин. Скільки енергії?"}
    answer: 300
    unit: {en: "Wh", uk: "Вт·год"}
    why: {en: "A quarter of 1200.", uk: "Чверть від 1200."}
    traps:
      - answer: "18000"
        why: {en: "Minutes are not hours.", uk: "Хвилини — не години."}
"""


@pytest.mark.parametrize("case", json.loads((Path(__file__).parent / "vectors" / "numbers.json").read_text("utf-8")))
def test_a_typed_number_reads_as_in_the_page(case: dict[str, object]) -> None:
    assert course_quiz.number_of_text(str(case["typed"]), ["Wh", "Вт·год"]) == case["value"]


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("    answer: 300\n", "    answer: 300 Wh\n", "how-much: answer: not a number"),
        ("    answer: 300\n", "", "how-much: answer: not a number"),
        ('answer: "18000"', 'answer: "300,0"', "trap 1: the same as the answer"),
        ('answer: "18000"', 'answer: "lots"', "trap 1: answer: not a number"),
        ("    answer: 300\n", '    answer: 300\n    code: "x"\n', "how-much: a number question has no code"),
        ('uk: "Вт·год"}', 'ru: "x"}', "how-much: no unit.uk"),
    ],
)
def test_check_refuses_a_broken_number(tmp_path: Path, old: str, new: str, expected: str) -> None:
    assert old in NUMBER
    errors = quiz_errors(make(tmp_path, QUIZ + NUMBER.replace(old, new, 1)))
    assert any(expected in error for error in errors), errors


@pytest.mark.parametrize(
    ("lang", "right", "unit"), [("en", "The right answer:", "Wh"), ("uk", "Правильна відповідь:", "Вт·год")]
)
def test_a_number_question_shows_no_code_words(tmp_path: Path, lang: str, right: str, unit: str) -> None:
    assert quiz_errors(make(tmp_path / "check", QUIZ + NUMBER)) == []
    page = page_of(tmp_path, f"blocks/one/{lang}.html", QUIZ + NUMBER)
    item = page.split('<li data-id="how-much"')[1].split("</details>")[0]
    assert right in item
    assert f"<code>300</code> {unit}" in item
    assert 'data-units="Wh|Вт·год"' in item
    for word in ("<pre", "The code prints", "Код надрукує", 'class="rules"'):
        assert word not in item
    assert "course_kinds.js" in page


def test_an_assistant_judges_a_number_and_keeps_output_exact() -> None:
    quiz, problems = course_quiz.parse_quiz((QUIZ + NUMBER + KINDS).encode(), ["en", "uk"])
    assert problems == []
    assert quiz is not None
    by_id = {question.id: question for question in quiz.questions}
    for typed, verdict in ((" 300,0 Вт·год ", "right"), ("300", "right"), ("300 W", "wrong"), ("30", "wrong")):
        assert course_mcp_tools.judged(by_id["how-much"], {"text": typed})[0] == verdict, typed
    assert course_mcp_tools.judged(by_id["what-prints"], {"text": " a <b>\n  c"})[0] == "wrong"
