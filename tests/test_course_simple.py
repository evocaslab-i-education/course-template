"""The closed part "In the simplest words" and the warning about blocks with nothing to try."""

from __future__ import annotations

from typing import TYPE_CHECKING

from course_simple import nothing_to_try, simple_problems, simple_warnings
from course_site import render

if TYPE_CHECKING:
    from pathlib import Path

COURSE = """format: course/1
course: c
title: {en: C}
languages: [en]
blocks:
  - {id: read, status: ready, title: {en: Read}}
  - {id: act, status: ready, title: {en: Act}}
  - {id: paged, status: draft, title: {en: Paged}, pages: [a.html]}
  - {id: later, status: planned, title: {en: Later}}
"""
GOOD = """Text.

> **In the simplest words**
>
> **Picture:** a queue.
>
> **Example:** person 95 of 100.
>
> **Where the picture stops:** requests do not wait in one line.

> An ordinary quote.
"""


def test_the_part_is_closed_and_an_ordinary_quote_stays() -> None:
    page = render(GOOD)
    assert page.count('<details class="simple">') == page.count("</details>") == 1
    assert "<summary><strong>In the simplest words</strong></summary>" in page
    assert "open" not in page.split("<details", 1)[1].split(">", 1)[0]
    assert page.count("<blockquote>") == 1


def test_a_part_without_its_limit_is_refused() -> None:
    files = {
        "en.md": GOOD.replace(
            "> **Where the picture stops:** requests do not wait in one line.\n", ""
        ).encode()
    }
    assert simple_problems("a", files, ["en"]) == [
        'a/en.md: simple part 1: it lacks "**Where the picture stops:** ..."'
    ]
    assert simple_problems("a", {"en.md": GOOD.encode()}, ["en"]) == []


def test_the_languages_have_the_same_number_of_parts() -> None:
    files = {"en.md": GOOD.encode(), "uk.md": "Текст.".encode()}
    assert simple_warnings("a", files, ["en", "uk"]) == [
        "a: the simple parts differ between the languages: en 1, uk 0"
    ]


def test_a_block_with_only_text_is_listed(tmp_path: Path) -> None:
    for name, file in (("read", "en.md"), ("act", "task-1.yaml"), ("paged", "en.md")):
        (tmp_path / "blocks" / name).mkdir(parents=True)
        _ = (tmp_path / "blocks" / name / file).write_text("x", "utf-8")
    _ = (tmp_path / "course.yaml").write_text(COURSE, "utf-8")
    assert nothing_to_try(tmp_path) == [
        "1 blocks have nothing to try on the page (docs/simple-words.md): read"
    ]


# Two "explain it simply" sentences from a newcomer's read: a picture alone is not yet a part.
SENTENCES = {
    "en": "Pressing the lift button twice calls one lift; dropping a coin twice costs two coins.",
    "uk": "Поставте всіх за зростом; медіана — це зріст того, хто посередині, хоч який високий останній.",
}


def test_one_sentence_of_analogy_is_refused_until_it_has_an_example_and_a_limit() -> None:
    for lang, heading, labels in (
        ("en", "In the simplest words", ("Picture", "Example", "Where the picture stops")),
        ("uk", "Найпростішими словами", ("Образ", "Приклад", "Де образ перестає бути правдою")),
    ):
        part = f"> **{heading}**\n>\n> **{labels[0]}:** {SENTENCES[lang]}\n"
        found = simple_problems("a", {f"{lang}.md": part.encode()}, [lang])
        assert [line.split('"**')[1].split(":**")[0] for line in found] == list(labels[1:])
        whole = part + "".join(f">\n> **{label}:** x.\n" for label in labels[1:])
        assert simple_problems("a", {f"{lang}.md": whole.encode()}, [lang]) == []
