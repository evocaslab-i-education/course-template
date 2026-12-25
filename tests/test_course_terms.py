"""The word list: an avoided word is reported with the better one, and code is left alone."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_terms
from course_check import check
from test_course_links import block, manifest, write_course


def written(text: str, lang: str = "uk") -> list[str]:
    return [word for _, word, _ in course_terms.found_words(text, lang)]


def test_the_list_is_complete_and_keeps_its_own_words() -> None:
    for term in course_terms.terms():
        assert term["term"] and term["uk"] and term["en"] and term["why"]
        assert not written(term["uk"], "uk"), term["term"]
        assert not written(term["en"], "en"), term["term"]


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Промисловий сервіс", ["Промисловий сервіс"]),
        ("Частини промислового\nсервісу.", ["промислового сервісу"]),
        ("Файл для продакшену.", ["продакшену"]),
        ("Перевірка здоров’я", ["Перевірка здоров'я"]),
        ("## Source chain", ["Source chain"]),
        ("Дивіться логіку й прологи.", []),
        ("Пишіть логи.", ["логи"]),
    ],
)
def test_whole_words_with_their_endings(text: str, found: list[str]) -> None:
    assert written(text) == found


@pytest.mark.parametrize(
    "text",
    [
        "`source chain`",
        "``a ` source chain``",
        "```rust\n// source chain\n```",
        "~~~\nsource chain\n~~~~",
        "  ```\n  source chain\n  ```",
        "<!-- source chain -->",
        "[text](source-chain.md) https://example.com/source chain-of-thought",
    ],
)
def test_code_comments_and_links_are_not_prose(text: str) -> None:
    assert written(text, "en") == []


def test_prose_after_code_keeps_its_line() -> None:
    text = "```\nx\n```\nOne `a` then the source chain."
    assert course_terms.found_words(text, "en") == [(4, "source chain", "chain of causes")]


def test_check_warns_in_lessons_hints_quizzes_and_the_manifest(tmp_path: Path) -> None:
    root = tmp_path / "demo"
    paths = "\n  - {id: standard, title: {uk: Промисловий сервіс, en: S}, blocks: [one]}"
    write_course(root, manifest("demo", block("one"), paths, ""))
    folder = root / "blocks" / "one"
    (folder / "hints.uk.md").write_text("# h\n\nДеплой.\n", encoding="utf-8")
    (folder / "quiz.yaml").write_text("- why: {uk: Юзер, en: a source chain}\n", encoding="utf-8")

    warnings = [line for line in check(root)[1] if "avoid '" in line]

    assert warnings == [
        "course.yaml: avoid 'Промисловий сервіс', write 'сервіс для реальних користувачів (production)'",
        "blocks/one/hints.uk.md:3: avoid 'Деплой', write 'розгортання (deployment)'",
        "blocks/one/quiz.yaml: avoid 'Юзер', write 'користувач'",
        "blocks/one/quiz.yaml: avoid 'source chain', write 'chain of causes'",
    ]
