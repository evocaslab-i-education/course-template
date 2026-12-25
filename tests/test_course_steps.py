"""`explainer.yaml` (explainer/1): what `check` refuses and the figures of a block page."""

import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_check
import course_site
import course_steps
import course_study
from test_course_links import block, manifest, write_course

OWNERSHIP = Path(__file__).parent / "examples" / "ownership" / "explainer.yaml"
SMALL = """format: explainer/1
picture: boxes
title: {en: "<b>Title</b>", uk: "Назва"}
cases:
  - id: one
    name: {en: "One", uk: "Один"}
    code: |
      let a = "</code></pre><script>alert(1)</script>";
      let b = a;
    steps:
      - line: 1
        say: {en: "First `<i>`.", uk: "Перше."}
        stack: [{name: a, value: "<img>", to: h1}]
        heap: [{id: h1, value: "<svg>"}]
      - line: 2
        ask:
          - {text: {en: "Yes <u>", uk: "Так"}, correct: true}
          - {text: {en: "No", uk: "Ні"}}
        say: {en: "Second.", uk: "Друге."}
        stack: [{name: a, state: moved}]
        error: "error: <oops>"
"""


def make(tmp_path: Path, explainer: str = SMALL) -> Path:
    root = tmp_path / "demo"
    write_course(root, manifest("demo", block("ownership") + block("two")))
    _ = (root / "blocks" / "ownership" / "explainer.yaml").write_text(explainer, encoding="utf-8")
    return root


def errors_of(root: Path) -> list[str]:
    return [error for error in course_check.check(root)[0] if "explainer" in error]


def page_of(root: Path, tmp_path: Path, lang: str, name: str = "ownership") -> str:
    _ = course_site.build_site(root, tmp_path / "site", strict=True)
    return (tmp_path / "site" / "blocks" / name / f"{lang}.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("text", [SMALL, OWNERSHIP.read_text(encoding="utf-8")])
def test_a_good_explainer_passes(tmp_path: Path, text: str) -> None:
    assert errors_of(make(tmp_path, text)) == []


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("format: explainer/1", "format: explainer/2", "expected `format: explainer/1`"),
        ("picture: boxes", "picture: graph", "unknown picture graph"),
        ("cases:", "cases: []\nold:", "no cases"),
        ("cases:", "cases: [", "not YAML"),
        ('uk: "Назва"', 'uk: ""', "file: no title.uk"),
        ('uk: "Друге."', 'uk: 5', "one: step 2: no say.uk"),
        ("line: 2", "line: 3", "one: step 2: the code has no line 3"),
        ("line: 2", "line: 2\n        lin: 1", "one: step 2: unknown key lin"),
        ("line: 2", "line: 2\n        line: 1", "line stands twice"),
        ("to: h1", "to: h2", "a points to h2, which the step does not have"),
        ("state: moved", "state: gone", "unknown state gone"),
        ("name: a, state", "state", "one: step 2: stack 1: no name"),
        ('id: h1, value: "<svg>"', 'id: h1', "one: step 1: heap 1: no value"),
        ('heap: [{id: h1', 'heap: [{id: h1, value: x}, {id: h1', "the heap id h1 stands twice"),
        ("stack: [{name: a, state: moved}]", "stack: a", "stack is not a list"),
        (", correct: true", "", "ask has one correct answer"),
        ('- {text: {en: "No", uk: "Ні"}}', "", "ask has 2 to 4 answers"),
        ("correct: true", "correct: maybe", "correct is true or false"),
        ('error: "error: <oops>"', "error: 5", "error is not a text"),
        ("  - id: one", "  - id: One!", "not a lower-case slug"),
        ("    steps:\n", "    steps: []\n    old:\n", "one: fewer than 2 steps"),
    ],
)
def test_check_refuses_a_broken_explainer(
    tmp_path: Path, old: str, new: str, expected: str
) -> None:
    assert old in SMALL
    errors = errors_of(make(tmp_path, SMALL.replace(old, new, 1)))
    assert any(expected in error for error in errors), errors
    assert all(error.startswith("ownership/explainer.yaml: ") for error in errors), errors


def test_two_cases_need_the_question_between_them(tmp_path: Path) -> None:
    second = SMALL.partition("cases:\n")[2]
    errors = errors_of(make(tmp_path, SMALL + second))
    assert any("two cases have the id one" in error for error in errors), errors
    assert any("file: no choose.en" in error for error in errors), errors


def test_a_strict_build_refuses_a_broken_explainer(tmp_path: Path) -> None:
    root = make(tmp_path, SMALL.replace("line: 2", "line: 9"))
    with pytest.raises(SystemExit, match="the code has no line 9"):
        _ = course_site.build_site(root, tmp_path / "site", strict=True)
    _ = course_site.build_site(root, tmp_path / "site")
    page = (tmp_path / "site" / "blocks" / "ownership" / "en.html").read_text(encoding="utf-8")
    assert 'id="steps"' not in page
    assert "course_steps.js" not in page


@pytest.mark.parametrize("lang", ["en", "uk"])
def test_the_page_holds_every_step_without_a_script(tmp_path: Path, lang: str) -> None:
    text = OWNERSHIP.read_text(encoding="utf-8")
    page = page_of(make(tmp_path, text), tmp_path, lang)
    explainer, problems = course_steps.parse_explainer(text.encode(), ["uk", "en"])
    assert explainer is not None, problems
    steps = [step for case in explainer.cases for step in case.steps]
    section = page.partition('<section id="steps"')[2].partition("</section>")[0]
    assert section.count("<figure>") == len(steps) == section.count("<figcaption>")
    assert section.count("<mark>") == len(steps)
    for case in explainer.cases:
        assert f'data-id="{case.id}"' in section
    for step in steps:
        assert course_site.render_line(step.say[lang]) in section
    # Nothing of it waits for the script, except the questions and their heading.
    assert section.count(" hidden") == section.count('class="predict" hidden') + 1
    assert 'class="choose" hidden' in section
    assert "error[E0382]: borrow of moved value: `a`" in section
    assert page.count('src="../../course_steps.js"') == 1
    assert (tmp_path / "site" / "course_steps.js").is_file()
    with zipfile.ZipFile(tmp_path / "site" / "offline.zip") as archive:
        assert any(name.endswith("/course_steps.js") for name in archive.namelist())


def test_text_from_the_data_is_never_html(tmp_path: Path) -> None:
    page = page_of(make(tmp_path), tmp_path, "en")
    section = page.partition('<section id="steps"')[2].partition("</section>")[0]
    for raw in ("<script>", "<b>", "<i>", "<u>", "<img>", "<svg>", "<oops>"):
        assert raw not in section
    assert "&lt;oops&gt;" in section
    assert "<code>&lt;i&gt;</code>" in section


def test_a_page_without_an_explainer_loads_no_script(tmp_path: Path) -> None:
    page = page_of(make(tmp_path), tmp_path, "en", "two")
    assert "course_steps.js" not in page
    assert 'id="steps"' not in page


def test_the_study_pack_only_names_the_file(tmp_path: Path) -> None:
    files = course_study.local_files(make(tmp_path), "ownership")
    groups, omitted = course_study.code_groups(files)
    assert "explainer.yaml" in omitted
    assert not any(groups.values())
