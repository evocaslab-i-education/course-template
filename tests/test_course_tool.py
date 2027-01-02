"""The course tool: what `check` refuses, and what `site` and `changelog` write."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course
import course_check
import course_map
import course_site

COURSE = """
format: course/1
course: demo
language: uk
languages: [uk, en]
blocks:
  - {id: one, kind: lesson, level: 1, requires: [], provides: [a], tags: [], status: draft, title: {uk: One, en: One}}
  - {id: two, kind: lesson, level: 1, requires: [one], provides: [b], tags: [], status: draft, title: {uk: Two, en: Two}}
paths:
  - {id: standard, title: {uk: S, en: S}, blocks: [one, two]}
skills: {a: {uk: A, en: A}, b: {uk: B, en: B}}
"""


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A valid course of two blocks."""
    _ = (tmp_path / "course.yaml").write_text(COURSE, encoding="utf-8")
    loaded = course_map.load(tmp_path)
    for block in loaded["blocks"]:
        folder = tmp_path / "blocks" / block["id"]
        folder.mkdir(parents=True)
        for lang in loaded["languages"]:
            text = f"# {block['id']}\n\n{course_map.need_box(loaded, block, lang)}\n"
            _ = (folder / f"{lang}.md").write_text(text, encoding="utf-8")
    return tmp_path


def edit(root: Path, old: str, new: str) -> None:
    file = root / "course.yaml"
    _ = file.write_text(file.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")


def test_a_valid_course_has_no_errors(root: Path) -> None:
    errors, warnings = course_check.check(root)
    assert errors == []
    assert all("not ready for study without AI" in w or ": teaching " in w for w in warnings)


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("format: course/1", "format: course/2", "expected `format: course/1`"),
        ("requires: []", "requires: [two]", "cyclic requires"),
        ("requires: [one]", "requires: [ghost]", "two: requires: unknown block ghost"),
        ("blocks: [one, two]", "blocks: [one, ghost]", "unknown block ghost"),
        ("provides: [b]", "provides: []", "provides nothing"),
        ("id: two,", "id: two, slot: one,", "same slot and variant as one"),
    ],
)
def test_check_refuses(root: Path, old: str, new: str, expected: str) -> None:
    edit(root, old, new)
    errors, _ = course_check.check(root)
    assert any(expected in error for error in errors), errors


def test_check_refuses_a_stale_box_a_foreign_file_and_an_untested_example(root: Path) -> None:
    _ = (root / "blocks" / "two" / "uk.md").write_text("# two\n\n> old\n", encoding="utf-8")
    _ = (root / "blocks" / "one" / "ex_a.py").write_text("# ../two/ex_b.py\n", encoding="utf-8")
    errors, _ = course_check.check(root)
    assert "two/uk.md: stale 'you need first' box" in errors
    assert "one: refers to two/ex_b.py" in errors
    assert "one: ex_a.py has no test" in errors


def test_site_links_pages_and_refuses_a_foreign_folder(root: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert course_site.build_site(root, out) == 8
    page = (out / "blocks" / "two" / "en.html").read_text(encoding="utf-8")
    assert 'href="../../blocks/one/en.html"' in page
    assert course_site.build_site(root, out) == 8
    with pytest.raises(SystemExit):
        _ = course_site.build_site(root, root)
    assert (root / "course.yaml").is_file()


def test_changelog_skips_none_lines() -> None:
    lines = course.entries(["feat: x\n\nchangelog: New block", "chore: y\n\nchangelog: none"])
    assert lines == ["New block"]
    assert course.section("v1", "2026-01-01", lines) == "## v1 (2026-01-01)\n\n- New block\n"
