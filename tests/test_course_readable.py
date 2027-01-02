"""`readable`: what a reader sees who opens the course on GitHub, not on its site."""

from pathlib import Path

import course_check
import course_readable
import course_study
from test_course_links import block, manifest, write_course
from test_course_pictures import ASK, SMALL, make, page_of

PUBLIC = (
    "visibility: public\ntitle: {en: Demo, uk: Демо}\ndescription: {en: About, uk: Про}\n"
    "licence: CC-BY-4.0\nauthors: Acme\nsite: https://courses.test/demo/\nrepository: acme/demo\n"
)
STOCK = "- No solutions to exercises here: they live in a private teacher repo.\n"


def course(root: Path, head: str = PUBLIC, more: str = "") -> Path:
    write_course(root, manifest("demo", block("one", more=more) + block("two", more=more), head=head))
    _ = (root / "README.md").write_text("# Demo\n\nAbout it.\n\n## Read\n\nText.\n", encoding="utf-8")
    return root


def read(file: Path) -> str:
    return file.read_text(encoding="utf-8")


def test_a_picture_link_leads_to_its_words(tmp_path: Path) -> None:
    root = make(tmp_path)
    assert course_readable.readable(root, write=True)
    folder = root / "blocks" / "push"
    assert "[How a commit *travels*](pictures-en.md#push)" in read(folder / "en.md")
    assert "(pictures-uk.md#push)" in read(folder / "uk.md")
    words = read(folder / "pictures-en.md")
    assert '<a id="push"></a>' in words
    assert "How a commit *travels*" in words
    assert "Two &lt;b&gt;places&lt;/b&gt;." in words
    assert course_readable.readable(root, write=False) == []


def test_the_site_and_the_pack_still_show_the_picture(tmp_path: Path) -> None:
    root = make(tmp_path)
    _ = course_readable.readable(root, write=True)
    assert [error for error in course_check.check(root)[0] if "picture" in error] == []
    page = page_of(root, tmp_path, "en")
    assert '<figure class="picture">' in page
    assert "pictures-en.md" not in page
    text = course_study.pack_text(root, course_readable.load_all(root), ("", "push"), "en")
    assert text is not None
    assert "pictures-en.md" not in text


def test_words_that_changed_are_an_error(tmp_path: Path) -> None:
    root = make(tmp_path, ask=ASK)
    _ = course_readable.readable(root, write=True)
    pictures = root / "blocks" / "push" / "pictures.yaml"
    _ = pictures.write_text(SMALL.replace("Два місця.", "Три місця."), encoding="utf-8")
    errors = course_check.check(root)[0]
    assert any("blocks/push/pictures-uk.md" in error and "readable" in error for error in errors)


def test_the_readme_says_free_how_long_and_for_a_class(tmp_path: Path) -> None:
    root = course(tmp_path)
    _ = course_readable.readable(root, write=True)
    readme = read(root / "README.md")
    assert readme.index("**Free.** Lessons: 2; the total time has not been measured.") < readme.index("## Read")
    assert "in your own class" in readme
    assert "name Acme" in readme
    assert "**Безкоштовно.**" in readme
    assert course_readable.readable(root, write=True) == []
    assert read(root / "README.md") == readme


def test_the_time_comes_from_the_minutes_of_the_blocks(tmp_path: Path) -> None:
    root = course(tmp_path, more=", minutes: 45")
    _ = course_readable.readable(root, write=True)
    assert "Lessons: 2; about 90 minutes." in read(root / "README.md")


def test_the_stock_line_about_a_private_repository_goes(tmp_path: Path) -> None:
    root = course(tmp_path)
    _ = (root / "AGENTS.md").write_text(f"# Agents\n\n{STOCK}", encoding="utf-8")
    _ = course_readable.readable(root, write=True)
    assert "private" not in read(root / "AGENTS.md")


def test_a_public_course_is_told_to_run_it(tmp_path: Path) -> None:
    warnings = course_check.check(course(tmp_path))[1]
    assert any("course.py readable" in warning for warning in warnings)


def test_a_private_course_is_not_told(tmp_path: Path) -> None:
    warnings = course_check.check(course(tmp_path, head=""))[1]
    assert not [warning for warning in warnings if "course.py readable" in warning]
