"""A course in Ukrainian, English and Russian, and a course in one language."""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_check
import course_readable
import course_exercises
import course_map
import course_site
import course_study
import course_terms
import course_time
from test_course_links import block, change, manifest, write_course

PATHS = "\n  - {id: standard, title: {uk: S, en: S}, blocks: [one, two]}"
SKILLS = "skills:\n  one: {uk: Перше, en: First}\n  two: {uk: Друге, en: Second}\n"
PUBLIC = (
    "visibility: public\ntitle: {uk: Демо, en: Demo}\ndescription: {uk: Про, en: About}\n"
    "licence: CC-BY-4.0\nauthors: Acme\nsite: https://courses.test/demo/\nrepository: acme/demo\nfeedback_email: course@example.org\n"
)
REPORTS = {
    "uk": "Повідомити або запропонувати",
    "en": "Report or suggest",
    "ru": "Сообщить или предложить",
}


def course(root: Path, *languages: str) -> Path:
    """Write a public course one <- two in the given languages; the first one is its own."""
    text = manifest("demo", block("one") + block("two", "one"), PATHS, SKILLS + PUBLIC)
    text = text.replace("{uk:", "{ru: Русский текст, uk:")
    for lang in {"uk", "en", "ru"} - set(languages):
        text = re.sub(rf"(?<=[{{ ]){lang}: [^,}}]+(, )?", "", text).replace(", }", "}")
    text = text.replace("languages: [uk, en]", f"languages: [{', '.join(languages)}]")
    write_course(root, text.replace("language: uk", f"language: {languages[0]}"))
    _ = (root / "README.md").write_text("`uv run --script tools/course.py check one/1`\n", encoding="utf-8")
    return root


def test_a_course_in_three_languages_passes_and_every_page_has_all(tmp_path: Path) -> None:
    root = course(tmp_path / "demo", "uk", "en", "ru")
    _ = course_readable.readable(root, write=True)
    errors, warnings = course_check.check(root)
    assert errors == []
    assert not [w for w in warnings if "not ready for study" not in w and ": teaching " not in w]
    out = root / "build" / "site"
    _ = course_site.build_site(root, out, strict=True)
    for name in ("index.{}.html", "tree.{}.html", "blocks/two/{}.html"):
        for lang in REPORTS:
            page = (out / name.format(lang)).read_text(encoding="utf-8")
            assert f'<html lang="{lang}">' in page
            assert re.findall(r'hreflang="([^"]+)"', page) == ["uk", "en", "ru", "x-default"]
            assert 'lang="ru" data-lang="ru" aria-label="RU, Русский"' in page
    page = (out / "blocks" / "two" / "ru.html").read_text(encoding="utf-8")
    assert "Сначала нужно" in page
    text = course_study.pack_text(root, course_map.load_all(root), ("", "two"), "ru")
    assert text is not None
    assert "Вы репетитор." in text


@pytest.mark.parametrize("languages", [("uk", "en", "ru"), ("uk", "en"), ("en", "ru"), ("en",)])
def test_the_report_link_speaks_the_languages_of_the_course(tmp_path: Path, languages: tuple[str, ...]) -> None:
    root = course(tmp_path / "demo", *languages)
    out = root / "build" / "site"
    _ = course_site.build_site(root, out, strict=True)
    page = (out / "blocks" / "one" / "en.html").read_text(encoding="utf-8")
    shown = re.findall(r'<p class="report"><a [^>]*>([^<]*)</a>', page)
    assert [set(text.split(" · ")) for text in shown] == [{REPORTS[lang] for lang in languages}]


@pytest.mark.parametrize("lang", ["uk", "en", "ru"])
def test_a_course_in_one_language_passes_and_needs_no_other(tmp_path: Path, lang: str) -> None:
    root = course(tmp_path / "demo", lang)
    assert course_check.check(root)[0] == []
    out = root / "build" / "site"
    _ = course_site.build_site(root, out, strict=True)
    written = {file.name for file in out.rglob("*.html")}
    assert written == {f"{name}.{lang}.html" for name in ("index", "tree", "news")} & written | {
        "index.html",
        f"{lang}.html",
    }
    page = (out / "blocks" / "two" / f"{lang}.html").read_text(encoding="utf-8")
    assert "data-ui-lang" not in page
    assert "hreflang" not in page


@pytest.mark.parametrize("title", ["Решение", "Решения", "Ответ", "Ответы", "Розв'язок", "Solution"])
def test_code_under_a_solution_heading_is_refused(title: str) -> None:
    text = f"# x\n\n## {title}\n\n```python\na + b\n```\n"
    assert course_exercises.text_solutions("x.md", text, []) == ["x.md: code under a solution heading"]


def test_a_word_may_be_avoided_in_any_language_that_has_a_word_file(tmp_path: Path) -> None:
    root = course(tmp_path / "demo", "uk", "en", "ru")
    change(root, "blocks:\n", "terms:\n  add: [{term: x, ru: ветка, avoid_ru: ['бранч*']}]\nblocks:\n")
    with (root / "blocks" / "one" / "ru.md").open("a", encoding="utf-8") as file:
        _ = file.write("\nНовый бранч.\n")
    errors, warnings = course_check.check(root)
    assert errors == []
    assert "blocks/one/ru.md:7: avoid «бранч», write: ветка" in warnings


def test_a_key_of_a_language_without_a_word_file_is_refused() -> None:
    problems: list[str] = []
    _ = course_terms.avoided([{"term": "x", "qq": "y", "avoid_qq": ["z"]}], "terms", problems)
    assert problems


def test_russian_is_read_as_slowly_as_ukrainian() -> None:
    counted = course_time.Counted(1000, 0)
    assert course_time.reading_minutes(counted, "ru") == course_time.reading_minutes(counted, "uk")
