"""A translation older than its source: `translations.yaml`, the warnings of `check` and `translated`."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course
import course_agent
import course_check
from test_course_links import block, change, manifest, write_course
from test_course_quiz import QUIZ

RECORD = "translations.yaml"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """Return a course of two blocks with a quiz and hints, English taken from the Ukrainian."""
    root = tmp_path / "demo"
    write_course(root, manifest("demo", block("one") + block("two", "one")))
    _ = (root / "blocks" / "one" / "quiz.yaml").write_text(QUIZ, encoding="utf-8")
    for lang in ("uk", "en"):
        file = root / "blocks" / "one" / f"hints.{lang}.md"
        _ = file.write_text("# H\n\n## 1\n\n### a\n\nx\n\n### b\n\ny\n", encoding="utf-8")
    return root


def translated(root: Path, *names: str) -> int:
    return course.main(["--root", str(root), "translated", "en", *names])


def old(root: Path) -> list[str]:
    """Return the warnings of `check` about translations."""
    return [line for line in course_check.check(root)[1] if "`translated en" in line]


def add(root: Path, name: str, text: str) -> None:
    with (root / name).open("a", encoding="utf-8") as file:
        _ = file.write(text)


def test_without_a_record_nothing_is_said(root: Path) -> None:
    add(root, "blocks/one/uk.md", "\nНове.\n")
    assert old(root) == []


def test_a_recorded_translation_is_fresh_whatever_the_dates(root: Path) -> None:
    assert translated(root, "course.yaml", "one", "two") == 0
    assert old(root) == []
    os.utime(root / "blocks" / "one" / "uk.md", (4e9, 4e9))
    add(root, "blocks/one/uk.md", "\n\n")
    add(root, "blocks/one/en.md", "\nA better sentence.\n")
    assert old(root) == []


@pytest.mark.parametrize(
    ("name", "text", "said"),
    [
        ("blocks/one/uk.md", "\nНове.\n", "one/en.md: older than uk.md"),
        ("blocks/one/hints.uk.md", "\nНове.\n", "one/hints.en.md: older than hints.uk.md"),
    ],
)
def test_a_changed_source_names_its_translation(root: Path, name: str, text: str, said: str) -> None:
    _ = translated(root, "course.yaml", "one", "two")
    add(root, name, text)
    assert [line.split(";")[0] for line in old(root)] == [said]
    assert translated(root, "one") == 0
    assert old(root) == []


def test_a_yaml_file_is_old_when_a_text_of_the_source_changed_and_only_then(root: Path) -> None:
    _ = translated(root, "course.yaml", "one", "two")
    change(root, "en: 'one EN'", "en: 'First'")
    quiz = root / "blocks" / "one" / "quiz.yaml"
    text = quiz.read_text(encoding="utf-8").replace("It prints it", "Prints")
    _ = quiz.write_text(f"# A comment.\n{text}", encoding="utf-8")
    assert old(root) == []
    _ = quiz.write_text(text.replace("Надрукує", "Виведе"), encoding="utf-8")
    change(root, "uk: 'one UK'", "uk: 'Перший'")
    assert [line.split(";")[0] for line in old(root)] == [
        "course.yaml: the en texts are older than the uk ones",
        "one/quiz.yaml: the en texts are older than the uk ones",
    ]


def test_a_text_that_was_never_recorded_is_named(root: Path) -> None:
    _ = translated(root, "course.yaml", "one")
    assert [line.split(";")[0] for line in old(root)] == ["two/en.md: not recorded as made from uk.md"]


def test_json_places_the_warning_in_its_file(root: Path) -> None:
    _ = translated(root, "course.yaml", "one", "two")
    add(root, "blocks/one/uk.md", "\nНове.\n")
    (found,) = [row for row in course_agent.findings(root) if "older than" in row["message"]]
    assert (found["level"], found["code"], found["file"]) == ("warning", "block", "blocks/one/en.md")


@pytest.mark.parametrize("arguments", [["en", "ghost"], ["uk", "one"], ["pl", "one"]])
def test_only_a_block_and_a_translated_language_can_be_recorded(root: Path, arguments: list[str]) -> None:
    with pytest.raises(SystemExit):
        _ = course.main(["--root", str(root), "translated", *arguments])
    assert not (root / RECORD).exists()


@pytest.mark.parametrize("text", ["[]", "format: other/1", "format: translations/1\nen: [x]", "a: ["])
def test_a_broken_record_is_an_error(root: Path, text: str) -> None:
    _ = (root / RECORD).write_text(text, encoding="utf-8")
    assert [line for line in course_check.check(root)[0] if line.startswith(f"{RECORD}: ")]
