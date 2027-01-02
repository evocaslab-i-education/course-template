"""Languages: a made-up one works with files and one list entry; names of skills; `hreflang`; the switch."""

import html
import json
import re
import shutil
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_check
import course_map
import course_site
import course_sources
import course_study
from test_course_links import (
    GIT,
    SHARED_HEAD,
    block,
    change,
    commit,
    consumer,
    demo,
    manifest,
    pinned,
    remotes,
    write_course,
)

__all__ = ["demo", "pinned", "remotes"]

PATHS = "\n  - {id: standard, title: {uk: S, en: S}, blocks: [one, two]}"
SKILLS = "skills:\n  one: {uk: Перше, en: First <skill>}\n  two: {uk: Друге, en: Second skill}\n"
# What a page or a pack holds beside the words of its language: names, codes and markup of the format.
NAMES = {"demo", "one", "two", "acme", "cc", "by", "en", "ua", "english", "українська", "course", "yaml", "md"}


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A course one <- two in two languages, with names for its skills."""
    more = ", importance: optional, needed_by: [{block: one, when: {uk: Коли, en: When}}]"
    blocks = block("one") + block("two", "one", more)
    head = f"{SKILLS}licence: CC-BY-4.0\nauthors: Acme\n"
    write_course(tmp_path / "demo", manifest("demo", blocks, PATHS, head))
    return tmp_path / "demo"


def made_up(text: str) -> str:
    """Return a text of the made-up language: every word becomes `zz`, the {places} stay."""
    return re.sub(r"\{[a-z]+\}|[^\W\d_]+", lambda word: word[0] if word[0][0] == "{" else "zz", text)


@pytest.fixture
def words(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A copy of the word files that a test may change."""
    folder = tmp_path / "course_words"
    _ = shutil.copytree(course_map.WORDS, folder)
    monkeypatch.setattr(course_map, "WORDS", folder)
    monkeypatch.setattr(course_map, "all_words", course_map.all_words.__wrapped__)
    monkeypatch.setattr(course_check, "all_words", course_map.all_words)
    return folder


def add_language(root: Path, words: Path) -> None:
    """Add the language `zz`: one list entry, a word file, texts, and the titles in course.yaml."""
    english = yaml.safe_load((words / "en.yaml").read_text(encoding="utf-8"))
    own = {part: {key: made_up(text) for key, text in found.items()} for part, found in english.items()}
    _ = (words / "zz.yaml").write_text(yaml.safe_dump(own), encoding="utf-8")
    change(root, "languages: [uk, en]", "languages: [uk, en, zz]")
    file = root / "course.yaml"
    _ = file.write_text(file.read_text(encoding="utf-8").replace("{uk:", "{zz: zz, uk:"), encoding="utf-8")
    course = course_map.load(root)
    for item in course["blocks"]:
        text = f"# zz\n\n{course_map.need_box(course, item, 'zz')}\n\nzz zz.\n"
        _ = (root / "blocks" / item["id"] / "zz.md").write_text(text, encoding="utf-8")


def visible(page: str) -> str:
    """Return what a person sees or hears of a page: its text and the attributes that hold words."""
    spoken = re.findall(r'(?:aria-label|title|data-(?!block|was|needs|pack|path|lang)[a-z-]+)="([^"]*)"', page)
    shown = html.unescape(" ".join([re.sub(r"<[^>]*>", " ", page), *spoken]))
    return re.sub(r"\{[a-z]+\}", "", shown)


@pytest.mark.usefixtures("drawn_by")
def test_a_new_language_needs_only_files_and_one_list_entry(root: Path, words: Path) -> None:
    add_language(root, words)
    errors, warnings = course_check.check(root)
    assert errors == []
    assert not [w for w in warnings if "not ready for study" not in w and ": teaching " not in w]
    out = root / "build" / "site"
    _ = course_site.build_site(root, out, strict=True)
    pages = [*out.rglob("*zz.html"), *out.rglob("pack.zz.md")]
    assert len(pages) == len(("index", "tree", "one", "two", "pack of one", "pack of two"))
    for file in pages:
        text = file.read_text(encoding="utf-8")
        shown = visible(text)
        if file.suffix == ".md":
            shown = re.sub(r"[0-9a-f]{32}|zz\.md", "", shown)
        else:
            assert '<html lang="zz">' in text
        other = {word.lower() for word in re.findall(r"[^\W\d_]+", shown)} - {"zz"} - NAMES
        assert not other, (file.name, other)


def test_the_switch_keeps_the_page_and_names_every_language(root: Path, words: Path) -> None:
    add_language(root, words)
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    page = (out / "blocks" / "two" / "uk.html").read_text(encoding="utf-8")
    switch = page[page.index('<div class="ui-lang"') : page.index("</header>")]
    assert 'role="group" aria-label="Мова"' in switch
    assert (
        '<a href="../../blocks/two/uk.html" lang="uk" data-lang="uk" aria-label="UA, Українська"'
        ' aria-current="true">UA</a>'
    ) in switch
    assert 'lang="en" data-lang="en" aria-label="EN, English">EN</a>' in switch
    assert switch.count("<a ") == len(("uk", "en", "zz"))
    assert switch.count("aria-current") == 1


@pytest.mark.parametrize(
    ("file", "address"),
    [("index.en.html", "index"), ("tree.uk.html", "tree"), ("blocks/two/en.html", "blocks/two/")],
)
def test_every_page_lists_all_its_languages(root: Path, file: str, address: str) -> None:
    change(root, "format: course/1", "format: course/1\nsite: https://courses.test/demo/")
    out = root / "build" / "site"
    _ = course_site.build_site(root, out, strict=True)
    base = f"https://courses.test/demo/{address}{'' if address.endswith('/') else '.'}"
    found = re.findall(
        r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">', (out / file).read_text(encoding="utf-8")
    )
    assert found == [(name, f"{base}{lang}.html") for name, lang in (("uk", "uk"), ("en", "en"), ("x-default", "uk"))]


def test_only_the_start_page_follows_the_reader(root: Path) -> None:
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    marked = [file.name for file in out.rglob("*.html") if "data-start>" in file.read_text(encoding="utf-8")]
    assert marked == ["index.html"]


def test_a_course_of_one_language_has_no_switch(root: Path) -> None:
    change(root, "languages: [uk, en]", "languages: [uk]")
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    page = (out / "tree.uk.html").read_text(encoding="utf-8")
    assert "data-ui-lang" not in page
    assert "hreflang" not in page


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("  see: See also\n", "", "tools/course_words/zz.yaml: no site.see"),
        ("  see: See also\n", "  see: See also\n  seen: x\n", "zz.yaml: unknown site.seen"),
        ("Step {number}", "Step", "zz.yaml: tree.step needs the places {number}"),
        ("See also", "See {also}", "zz.yaml: site.see needs the places none"),
        ("tree:\n", "wood:\n", "zz.yaml: unknown part wood"),
    ],
)
def test_check_names_what_a_word_file_lacks(root: Path, words: Path, old: str, new: str, expected: str) -> None:
    add_language(root, words)
    text = (words / "en.yaml").read_text(encoding="utf-8")
    assert old in text
    _ = (words / "zz.yaml").write_text(text.replace(old, new, 1), encoding="utf-8")
    errors, _ = course_check.check(root)
    assert any(expected in error for error in errors), errors


def test_a_language_without_a_word_file_is_named_and_shown_in_english(root: Path, words: Path) -> None:
    add_language(root, words)
    (words / "zz.yaml").unlink()
    errors, _ = course_check.check(root)
    assert errors == ["tools/course_words/zz.yaml: missing; the tool's own words in zz stand there"]
    assert course_map.words("tree", "zz") == course_map.words("tree", "en")


def test_the_word_files_of_the_tool_are_complete() -> None:
    languages = [file.stem for file in course_map.WORDS.glob("*.yaml")]
    assert sorted(languages) == ["en", "ru", "uk"]
    assert [problem for lang in languages for problem in course_map.word_problems(lang)] == []


def test_skills_have_names_in_the_tree_and_the_pack(root: Path) -> None:
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    assert "First &lt;skill&gt;." in (out / "tree.en.html").read_text(encoding="utf-8")
    assert "Друге." in (out / "tree.uk.html").read_text(encoding="utf-8")
    tree = json.loads((out / "tree.json").read_text(encoding="utf-8"))
    assert tree["skills"]["two"] == {"uk": "Друге", "en": "Second skill"}
    assert tree["nodes"][1]["provides"] == ["two"]
    text = course_study.pack_text(root, course_map.load_all(root), ("", "two"), "en")
    assert text is not None
    assert "the learner has: Second skill\n" in text


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("  two: {uk: Друге, en: Second skill}\n", "", ["skill two: no title in uk", "skill two: no title in en"]),
        (", en: Second skill", "", ["skill two: no title in en"]),
        ("  two: {uk", "  too: {uk: x, en: x}\n  two: {uk", ["skill too: no block provides it"]),
        (SKILLS, "", []),
    ],
)
def test_check_names_a_skill_without_a_title(root: Path, old: str, new: str, expected: list[str]) -> None:
    change(root, old, new)
    errors, warnings = course_check.check(root)
    assert errors == expected
    assert any("no `skills`" in line for line in warnings) == (old == SKILLS)


def test_a_linked_course_brings_the_names_of_its_skills(
    tmp_path: Path, remotes: Path
) -> None:
    shared = remotes / f"{GIT}.git"
    head = SHARED_HEAD + "skills: {what-is-git: {uk: Гіт, en: Git ideas}, first-commit: {uk: К, en: Commits}}\n"
    blocks = block("what-is-git") + block("first-commit", "what-is-git")
    write_course(shared, manifest("git-course", blocks, head=head))
    root = consumer(tmp_path / "demo", commit(shared))
    course_sources.write_lock(root)
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    page = (out / "tree.en.html").read_text(encoding="utf-8")
    assert "Gives: Git ideas." in page
    assert "Gives: own." in page


@pytest.mark.parametrize("site", ["http://courses.test/", "https://courses.test/demo", 'https://c.test/"x/'])
def test_the_site_address_is_https_and_ends_with_a_slash(root: Path, site: str) -> None:
    change(root, "format: course/1", f"format: course/1\nsite: '{site}'")
    assert any("site is not https" in error for error in course_check.check(root)[0])
