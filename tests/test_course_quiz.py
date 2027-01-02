"""`quiz.yaml` (quiz/1): what `check` refuses, the page of a block and the shuffle."""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_check
import course_quiz
import course_site
from test_course_links import block, manifest, write_course

VECTORS = Path(__file__).parent / "vectors" / "shuffle.json"
SCRIPT = Path(__file__).parent.parent / "template" / "tools" / "course_quiz.js"
QUIZ = """format: quiz/1
questions:
  - id: string-move
    section: 1
    kind: predict
    prompt: {en: "What does `this` <b>do</b>?", uk: "Що це?"}
    code: |
      let b = a;  // </code></pre><script>alert(1)</script>
    choices:
      - id: moved
        correct: true
        text: {en: "It does not compile", uk: "Не скомпілюється"}
        why: {en: "The value is moved.", uk: "Значення переміщено."}
      - id: prints
        pin: true
        text: {en: "It prints it", uk: "Надрукує"}
        why: {en: "Only a `Copy` type.", uk: "Лише `Copy`."}
"""


def make(tmp_path: Path, quiz: str = QUIZ) -> Path:
    root = tmp_path / "demo"
    write_course(root, manifest("demo", block("one")))
    for lang in ("uk", "en"):
        file = root / "blocks" / "one" / f"{lang}.md"
        _ = file.write_text(file.read_text(encoding="utf-8") + "\n## Part\n\nText.\n", "utf-8")
    _ = (root / "blocks" / "one" / "quiz.yaml").write_text(quiz, encoding="utf-8")
    return root


def quiz_errors(root: Path) -> list[str]:
    return [error for error in course_check.check(root)[0] if "quiz" in error]


def test_a_good_quiz_passes(tmp_path: Path) -> None:
    assert quiz_errors(make(tmp_path)) == []


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ('why: {en: "The value is moved.", uk: "Значення переміщено."}', "", "moved: no why.en"),
        ('why: {en: "The value is moved.", uk: "Значення переміщено."}', "why: {en: x}", "moved: no why.uk"),
        ('uk: "Що це?"', 'uk: ""', "string-move: no prompt.uk"),
        ('uk: "Не скомпілюється"', 'uk: 5', "moved: no text.uk"),
        ("        correct: true\n", "", "string-move: no correct choice"),
        ("correct: true", "correct: yes please", "moved: correct is true or false"),
        ("id: prints", "id: moved", "string-move: two choices have the id moved"),
        ("id: prints", "id: Prints!", "not a lower-case slug"),
        ("    section: 1\n", "    sektion: 1\n", "string-move: unknown key sektion"),
        ("pin: true", "pinned: true", "prints: unknown key pinned"),
        ("format: quiz/1", "format: quiz/1\nshufle: false", "unknown key shufle"),
        ("format: quiz/1", "format: quiz/2", "expected `format: quiz/1`"),
        ("section: 1", "section: 2", "section 2 does not exist"),
        ("section: 1", "section: true", "section is a number"),
        ("kind: predict", "kind: guess", "unknown kind guess"),
        ("kind: predict", "type: sort", "unknown type sort"),
        ("kind: predict", "rev: 0", "rev is a number, 1 or more"),
        ("kind: predict", "kind: predict\n    kind: recall", "kind stands twice"),
        ("questions:", "questions: []\nold:", "no questions"),
        ("questions:", "questions: [", "not YAML"),
        ("kind: predict", "code: 2026-02-30", "not YAML"),
        ('uk: "Що це?"', 'uk: "Що це?", ukr: 5', "string-move: prompt.ukr is not a language code"),
        ('uk: "Що це?"', 'uk: "Що це?", de: 5', "string-move: prompt.de is not a text"),
    ],
)
def test_check_refuses_a_broken_quiz(tmp_path: Path, old: str, new: str, expected: str) -> None:
    assert old in QUIZ
    errors = quiz_errors(make(tmp_path, QUIZ.replace(old, new, 1)))
    assert any(expected in error for error in errors), errors


def test_a_clearly_longest_right_choice_is_a_warning(tmp_path: Path) -> None:
    errors, warnings = course_check.check(make(tmp_path))
    assert not [error for error in errors if "quiz" in error]
    hint = "one/quiz.yaml: en: the right choice is clearly the longest in 1 of 1 choice questions"
    assert hint in warnings


def test_a_long_wrong_choice_takes_the_warning_away(tmp_path: Path) -> None:
    quiz = QUIZ.replace('"It prints it"', '"It prints the text"').replace('"Надрукує"', '"Надрукує текст"')
    warnings = course_check.check(make(tmp_path, quiz))[1]
    assert not [warning for warning in warnings if "longest" in warning]


def asked(count: int, right: str, wrong: str, first: int = 0) -> str:
    """Return questions with one right and one wrong choice, the same text in both languages."""
    return "".join(
        f"  - id: q{at}\n"
        # Quoted: a bare `?` ends a plain value inside `{...}`.
        f'    prompt: {{en: "Which?", uk: "Що?"}}\n'
        f"    choices:\n"
        f"      - {{id: a, correct: true, text: {{en: {right}, uk: {right}}}, why: {{en: y, uk: y}}}}\n"
        f"      - {{id: b, text: {{en: {wrong}, uk: {wrong}}}, why: {{en: n, uk: n}}}}\n"
        for at in range(first, first + count)
    )


def lengths(tmp_path: Path, questions: str, setting: str = "") -> tuple[list[str], list[str]]:
    """Return what `check` says about the length of the choices: errors, warnings."""
    root = make(tmp_path, f"format: quiz/1\nquestions:\n{questions}")
    file = root / "course.yaml"
    _ = file.write_text(file.read_text(encoding="utf-8") + setting, "utf-8")
    errors, warnings = course_check.check(root)
    # A quiz that does not parse is not counted, and every share would be empty.
    assert not [one for one in errors if "quiz.yaml" in one], errors
    return (
        [one for one in errors if "quiz lengths" in one or "quiz_length" in one],
        [one for one in warnings if "quiz lengths" in one],
    )


BIASED = asked(19, "four", "sixsix") + asked(1, "a", "a long wrong one", first=19)
FAIR = (
    asked(8, "four", "sixsix")
    + asked(8, "sixsix", "four", first=8)
    + asked(4, "same", "size", first=16)
)


def test_a_biased_quiz_is_a_warning_with_the_largest_difference_first(tmp_path: Path) -> None:
    errors, warnings = lengths(tmp_path, BIASED)
    assert errors == []
    assert [one.split(":")[1].strip() for one in warnings] == ["uk", "en"]
    assert "strictly shortest in 20 of 20 questions (100 %, it has to be under 50 %)" in warnings[0]
    assert "first: one/q19 (15), one/q0 (2)," in warnings[0]
    assert warnings[0].endswith("and 10 more")


def test_a_course_can_refuse_a_biased_quiz(tmp_path: Path) -> None:
    errors, warnings = lengths(tmp_path, BIASED, "quiz_length: {fail: true}\n")
    assert len(errors) == 2
    assert warnings == []


def test_the_longest_choice_is_counted_too(tmp_path: Path) -> None:
    questions = asked(10, "sixsix", "four") + asked(10, "same", "size", first=10)
    errors, warnings = lengths(tmp_path, questions, "quiz_length: {fail: true}\n")
    assert "strictly longest in 10 of 20 questions (50 %" in errors[0]
    assert warnings == []
    assert lengths(tmp_path / "limit", questions, "quiz_length: {fail: true, limit: 51}\n") == ([], [])


def test_a_fair_quiz_passes_and_its_shares_are_shown(tmp_path: Path) -> None:
    assert lengths(tmp_path, FAIR, "quiz_length: {fail: true}\n") == ([], [])
    root = tmp_path / "demo"
    shares = course_check.quiz_lengths(root, course_check.load_all(root)[""]).shares
    assert shares[1] == (
        "quiz lengths: en: the right choice is strictly longest in 40 %"
        " and strictly shortest in 40 % of 20 questions"
    )


def test_a_small_quiz_is_only_reported(tmp_path: Path) -> None:
    assert lengths(tmp_path, asked(19, "four", "sixsix"), "quiz_length: {fail: true}\n") == ([], [])
    root = tmp_path / "demo"
    shares = course_check.quiz_lengths(root, course_check.load_all(root)[""]).shares
    assert shares[1].endswith("shortest in 100 % of 19 questions (under 20: report only)")


def test_two_right_choices_are_not_counted(tmp_path: Path) -> None:
    both = asked(1, "four", "sixsix").replace("{id: b, ", "{id: b, correct: true, ")
    root = make(tmp_path, f"format: quiz/1\nquestions:\n{both}")
    assert quiz_errors(root) == []
    assert course_check.quiz_lengths(root, course_check.load_all(root)[""]).shares == []


@pytest.mark.parametrize("setting", ["true", "{limit: 0}", "{fail: 1}", "{limits: 40}"])
def test_a_wrong_length_setting_is_refused(tmp_path: Path, setting: str) -> None:
    errors, _ = lengths(tmp_path, FAIR, f"quiz_length: {setting}\n")
    assert errors == [
        "course.yaml: quiz_length: it holds `limit` (a number from 1 to 100) and `fail` (true or false)"
    ]


def test_two_questions_cannot_share_an_id(tmp_path: Path) -> None:
    second = QUIZ.partition("questions:\n")[2]
    errors = quiz_errors(make(tmp_path, QUIZ + second))
    assert any("two questions have the id string-move" in error for error in errors), errors


def test_the_languages_of_a_block_have_the_same_parts(tmp_path: Path) -> None:
    root = make(tmp_path)
    file = root / "blocks" / "one" / "uk.md"
    _ = file.write_text(file.read_text(encoding="utf-8") + "\n## Ще\n\nТекст.\n", "utf-8")
    assert any("different numbers of `##` parts" in error for error in quiz_errors(root))


def page_of(root: Path, tmp_path: Path, lang: str) -> str:
    _ = course_site.build_site(root, tmp_path / "site")
    return (tmp_path / "site" / "blocks" / "one" / f"{lang}.html").read_text(encoding="utf-8")


def test_the_page_lists_the_questions_with_closed_answers(tmp_path: Path) -> None:
    page = page_of(make(tmp_path), tmp_path, "en")
    start = page.index('<section id="quiz"')
    quiz = page[start : page.index("</section>", start)]
    assert 'data-quiz="demo/one"' in quiz
    assert "<details><summary>Answer and explanations</summary>" in quiz
    assert "<details open" not in quiz
    assert quiz.index("It does not compile") < quiz.index("<details>")
    assert quiz.index("The value is moved.") > quiz.index("<details>")
    assert 'data-id="prints" data-pin' in quiz
    # A text of a quiz is text: no HTML of its own, also in the code.
    assert "<script>alert" not in quiz
    assert "<b>" not in quiz
    assert 'src="../../course_quiz.js"' in page
    assert (tmp_path / "site" / "course_quiz.js").is_file()


def test_the_page_speaks_ukrainian(tmp_path: Path) -> None:
    page = page_of(make(tmp_path), tmp_path, "uk")
    assert "Відповідь і пояснення" in page
    assert "Значення переміщено." in page


def test_a_page_without_a_quiz_has_no_quiz_script(tmp_path: Path) -> None:
    write_course(tmp_path / "demo", manifest("demo", block("one")))
    assert "course_quiz.js" not in page_of(tmp_path / "demo", tmp_path, "en")


# The same shuffle written a second time: the vectors are not only what the script says about itself.
def fnv1a(text: str) -> int:
    value = 0x811C9DC5
    for byte in text.encode():
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def order(seed: int, name: str, pinned: list[bool]) -> list[int]:
    state = fnv1a(f"{seed}:{name}")

    def times(a: int, b: int) -> int:
        return (a * b) & 0xFFFFFFFF

    def number() -> float:
        nonlocal state
        state = (state + 0x6D2B79F5) & 0xFFFFFFFF
        t = times(state ^ (state >> 15), state | 1)
        t ^= (t + times(t ^ (t >> 7), t | 61)) & 0xFFFFFFFF
        return (t ^ (t >> 14)) / 4294967296

    free = [i for i, fixed in enumerate(pinned) if not fixed]
    for i in range(len(free) - 1, 0, -1):
        j = int(number() * (i + 1))
        free[i], free[j] = free[j], free[i]
    moved = iter(free)
    return [i if fixed else next(moved) for i, fixed in enumerate(pinned)]


def test_the_vectors_are_the_shuffle() -> None:
    cases = json.loads(VECTORS.read_text(encoding="utf-8"))
    assert len(cases) >= 8
    for case in cases:
        assert order(case["seed"], case["name"], case["pinned"]) == case["order"], case


def test_the_script_shuffles_as_the_vectors_say() -> None:
    program = (
        "const quiz = require(process.argv[1]); const cases = require(process.argv[2]);"
        "console.log(JSON.stringify(cases.map((c) => quiz.order(c.seed, c.name, c.pinned))));"
    )
    done = subprocess.run(
        ["node", "-e", program, str(SCRIPT), str(VECTORS)],
        check=True,
        capture_output=True,
        text=True,
    )
    cases = json.loads(VECTORS.read_text(encoding="utf-8"))
    assert json.loads(done.stdout) == [case["order"] for case in cases]


def test_a_course_with_a_quiz_has_a_page_of_what_is_due(tmp_path: Path) -> None:
    out = tmp_path / "site"
    _ = course_site.build_site(make(tmp_path), out)
    page = (out / "due.uk.html").read_text(encoding="utf-8")
    assert "На сьогодні" in page
    assert '<li data-id="string-move" data-rev="1" data-quiz="demo/one"' in page
    assert '<ol class="questions" hidden>' in page
    assert "<noscript>" in page
    assert page.index("course_schedule.js") < page.index("course_quiz.js")
    assert 'href="blocks/one/uk.html"' in page
    assert 'href="due.en.html"' in (out / "index.en.html").read_text(encoding="utf-8")
    block_page = (out / "blocks" / "one" / "en.html").read_text(encoding="utf-8")
    assert "course_schedule.js" in block_page


def test_a_block_with_a_quiz_offers_to_take_it_first(tmp_path: Path) -> None:
    root = make(tmp_path)
    page = page_of(root, tmp_path, "en")
    assert '<div id="know" hidden>' in page
    assert "Go to the quiz</button>" in page
    # The run itself says what a right answer to everything does.
    assert "Every answer right at the first try marks this block done." in page
    assert page.index("</h1>") < page.index('id="know"') < page.index('<section id="quiz"')
    assert page.count('<section id="quiz"') == 1
    assert 'data-proved="' in page
    assert "Одразу до тесту" in page_of(root, tmp_path, "uk")
    (root / "blocks" / "one" / "quiz.yaml").unlink()
    assert 'id="know"' not in page_of(root, tmp_path, "en")


def test_every_page_has_the_list_of_quizzes_for_the_weakest_blocks(tmp_path: Path) -> None:
    out = tmp_path / "site"
    _ = course_site.build_site(make(tmp_path), out)
    script = (out / "quizzed.en.js").read_text(encoding="utf-8")
    assert json.loads(script.removeprefix("window.courseQuizzed = ").removesuffix(";\n")) == [
        {
            "names": ["demo/one"],
            "title": "one EN",
            "url": "blocks/one/en.html",
            "questions": [["string-move", 1]],
        }
    ]
    page = (out / "blocks" / "one" / "en.html").read_text(encoding="utf-8")
    assert '<div class="weak"></div>' in page
    assert 'data-up="../../"' in page
    assert page.index("quizzed.en.js") < page.index("course_schedule.js") < page.index("course_progress.js")
    assert page.count('src="../../course_schedule.js"') == 1


NO_READING = "one/quiz.yaml: the block has code, but no question of type `output` or `line`"
LINE_QUESTION = """  - id: which-line
    type: line
    prompt: {en: "Which line?", uk: "Який рядок?"}
    code: |
      a = 1
      b = 2
      c = 3
    choices:
      - line: 1
        correct: true
        why: {en: "One.", uk: "Один."}
      - line: 2
        why: {en: "Two.", uk: "Два."}
      - line: 3
        why: {en: "Three.", uk: "Три."}
"""


@pytest.mark.parametrize("code", ["text", "file", "none"])
def test_a_block_with_code_and_only_choices_is_a_warning(tmp_path: Path, code: str) -> None:
    root = make(tmp_path)
    folder = root / "blocks" / "one"
    if code == "text":
        text = (folder / "en.md").read_text(encoding="utf-8")
        _ = (folder / "en.md").write_text(text + "\n```python\nprint(1)\n```\n", "utf-8")
    if code == "file":
        _ = (folder / "ex_hello.py").write_text("print(1)\n", "utf-8")
    errors, warnings = course_check.check(root)
    assert (NO_READING in warnings) == (code != "none")
    assert NO_READING not in errors
    _ = (folder / "quiz.yaml").write_text(QUIZ + LINE_QUESTION, "utf-8")
    assert NO_READING not in course_check.check(root)[1]


def test_the_pool_of_an_order_question_never_shows_the_answer() -> None:
    lines, why = ["first", "second"], {"en": "why", "uk": "why"}
    render = cast("course_quiz.Renderers", SimpleNamespace(line=str))
    for number in range(60):
        question = course_quiz.Question(
            id=f"q{number}", rev=1, section=None, prompt=why, code="", shuffle=False, choices=[], type="order",
            output="", model={}, why=why, wrong=[course_quiz.Wrong("stray", why)], lines=lines, points=[], unit={},
        )  # fmt: skip
        pool = course_quiz.order_parts(question, "en", render)[0]
        assert pool.index("second") < pool.index("first"), question.id


def test_a_course_without_a_quiz_has_no_due_page(tmp_path: Path) -> None:
    root = make(tmp_path)
    (root / "blocks" / "one" / "quiz.yaml").unlink()
    out = tmp_path / "site"
    _ = course_site.build_site(root, out)
    assert not (out / "due.en.html").exists()
    assert "due." not in (out / "index.en.html").read_text(encoding="utf-8")
