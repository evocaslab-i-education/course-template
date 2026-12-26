"""The word check: avoided words in the texts for learners are warnings with the better word."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_agent
import course_check
import course_terms

from test_course_links import block, change, manifest, write_course

QUIZ = """format: quiz/1
questions:
  - id: q
    prompt:
      uk: |
        Перший рядок.
        Де тут папка?
      en: Where is it, `production service`?
    code: |
      production service
"""


@pytest.fixture
def root(tmp_path: Path) -> Path:
    folder = tmp_path / "demo"
    write_course(folder, manifest("demo", block("one")))
    return folder


def write(root: Path, name: str, text: str) -> None:
    _ = (root / "blocks" / "one" / name).write_text(text, encoding="utf-8")


def found(root: Path) -> list[str]:
    course = course_check.load_all(root)[""]
    errors, warnings = course_terms.term_problems(root, course)
    assert errors == []
    return warnings


def test_an_avoided_word_is_a_warning_with_the_better_one(root: Path) -> None:
    write(root, "uk.md", "# one\n\nПерший рядок,\nа тут **промисловому**\nсервісу кінець.\n")
    errors, warnings = course_check.check(root)
    assert not [error for error in errors if "avoid" in error]
    better ="сервер, яким користуються справжні люди (production)"
    line = f"blocks/one/uk.md:4: avoid «промисловому сервісу», write: {better}"
    assert line in warnings


def test_code_addresses_and_file_names_are_not_prose(root: Path) -> None:
    write(
        root,
        "en.md",
        "# one\n\n`production service`\n\n```text\nproduction service\n```\n\n"
        "1. Step:\n\n   ~~~\n   production service\n   ~~~\n\n"
        "[the guide](https://example.org/green checks) <https://example.org/compromised>\n"
        "See https://example.org/compromised and docs/compromised.md.\n\n"
        "<!-- production service -->\n",
    )
    assert found(root) == []


def test_link_texts_tables_hints_and_self_checks_are_read(root: Path) -> None:
    write(root, "en.md", "# one\n\n[green checks](x.md)\n\n| a |\n| --- |\n| compromised |\n")
    write(root, "hints.en.md", "## T\n\n### 1\n\nA Production Service.\n")
    write(root, "self-check.uk.md", "## Q\n\nЦе вендор.\n")
    assert [warning.split(", write")[0] for warning in found(root)] == [
        "blocks/one/en.md:3: avoid «green checks»",
        "blocks/one/en.md:7: avoid «compromised»",
        "blocks/one/hints.en.md:5: avoid «Production Service»",
        "blocks/one/self-check.uk.md:3: avoid «вендор»",
    ]


def test_quizzes_titles_and_change_notes_are_read_per_language(root: Path) -> None:
    write(root, "quiz.yaml", QUIZ)
    change(root, "uk: 'one UK'", "uk: 'Папка і production service'")
    change(
        root,
        "status: draft",
        "status: draft, version: 2, changes: [{version: 2, date: 2026-12-25, kind: added,"
        " text: {uk: 'Ще одна папка', en: 'A papka, not a folder; green checks'}}]",
    )
    assert [warning.split(", write")[0] for warning in found(root)] == [
        "course.yaml:6: avoid «green checks»",
        "course.yaml:6: avoid «Папка»",
        "course.yaml:6: avoid «папка»",
        "blocks/one/quiz.yaml:7: avoid «папка»",
    ]


def test_a_course_adds_words_and_allows_one_with_a_reason(root: Path) -> None:
    write(root, "uk.md", "# one\n\nПапка та бекап.\n")
    terms = (
        "terms:\n"
        "  add: [{term: backup, uk: резервна копія, avoid_uk: ['бекап*']}]\n"
        "  allow: [{word: 'папк*', reason: 'the program says so'}]\n"
    )
    change(root, "blocks:\n", f"{terms}blocks:\n")
    assert found(root) == ["blocks/one/uk.md:3: avoid «бекап», write: резервна копія"]


@pytest.mark.parametrize(
    ("terms", "expected"),
    [
        ("[]", "course.yaml: terms: it holds `add` and `allow`"),
        ("{allow: [{word: vendor}]}", "`word` and the `reason`"),
        ("{add: [{term: x, avoid_uk: ['ікс']}]}", "x: avoid_uk has no better word under `uk`"),
        ("{add: [{term: x, uk: y, avoid_uk: ікс}]}", "x: avoid_uk is not a list of phrases"),
        ("{add: [{uk: y}]}", "an entry is `term`"),
    ],
)
def test_a_broken_list_of_the_course_is_an_error(root: Path, terms: str, expected: str) -> None:
    change(root, "blocks:\n", f"terms: {terms}\nblocks:\n")
    errors = course_check.check(root)[0]
    assert [error for error in errors if expected in error], errors


def test_allowing_a_word_that_is_not_listed_is_said(root: Path) -> None:
    change(root, "blocks:\n", "terms: {allow: [{word: ghost, reason: r}]}\nblocks:\n")
    assert "course.yaml: terms.allow: 'ghost' is not in the list" in course_check.check(root)[1]


def test_json_names_the_file_and_the_line(root: Path) -> None:
    write(root, "en.md", "# one\n\nThe vendor.\n")
    finding = next(item for item in course_agent.findings(root) if item["code"] == "words")
    assert (finding["file"], finding["line"]) == ("blocks/one/en.md", 3)


def test_the_list_of_all_courses_reads() -> None:
    assert len(course_terms.shared()) > len("a list")


def test_slang_is_warned_and_longer_words_are_not(root: Path) -> None:
    write(root, "uk.md", "# one\n\nЗадеплоїли білд, а юзер читає логи.\n\nБагато мереж і логіка.\n")
    assert [warning.split(", write")[0] for warning in found(root)] == [
        "blocks/one/uk.md:3: avoid «Задеплоїли»",
        "blocks/one/uk.md:3: avoid «білд»",
        "blocks/one/uk.md:3: avoid «логи»",
        "blocks/one/uk.md:3: avoid «юзер»",
    ]
