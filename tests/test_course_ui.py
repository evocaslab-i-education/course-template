"""The site stands on the released files of the UI kit, unchanged, and has no colour of its own."""

import gzip
import re
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_site
from test_course_links import block, manifest, write_course
from test_course_kinds import ALL
from test_course_quiz import QUIZ

# Kilobytes of all styles and scripts of the heaviest page (one with a quiz), compressed.
# 25 before the map of a block and "updated since you finished it", which add three files.
MOST_KB = 29


@pytest.fixture
def out(tmp_path: Path) -> Path:
    """The built site of a course with one block."""
    write_course(tmp_path / "demo", manifest("demo", block("one")))
    quiz = tmp_path / "demo" / "blocks" / "one" / "quiz.yaml"
    _ = quiz.write_text(QUIZ.replace("    section: 1\n", ""), encoding="utf-8")
    _ = course_site.build_site(tmp_path / "demo", tmp_path / "site")
    return tmp_path / "site"


def test_a_page_loads_only_files_of_the_site(out: Path) -> None:
    file = out / "blocks" / "one" / "en.html"
    page = file.read_text(encoding="utf-8")
    links = re.findall(r'<(?:link rel="stylesheet" href|script src)="([^"]+)"', page)
    files = [(file.parent / link).resolve() for link in links]
    assert all(item.is_file() and item.is_relative_to(out.resolve()) for item in files)
    kit = {item.name for item in files if item.parent.name == "ui"}
    assert kit == {"theme-init.js", "tokens.css", "ui.css", "parts.css", "code.css", "ui.js"}
    assert "MIT License" in (out / "ui" / "LICENSE").read_text(encoding="utf-8")
    assert sum(len(gzip.compress(item.read_bytes())) for item in files) < MOST_KB * 1000


def test_the_rarer_types_cost_only_their_own_pages(tmp_path: Path) -> None:
    write_course(tmp_path / "demo", manifest("demo", block("one")))
    quiz = tmp_path / "demo" / "blocks" / "one" / "quiz.yaml"
    _ = quiz.write_text(ALL.replace("    section: 1\n", ""), encoding="utf-8")
    _ = course_site.build_site(tmp_path / "demo", tmp_path / "site")
    file = tmp_path / "site" / "blocks" / "one" / "en.html"
    links = re.findall(r'<(?:link rel="stylesheet" href|script src)="([^"]+)"', file.read_text("utf-8"))
    sizes = {link.rpartition("/")[2]: len(gzip.compress((file.parent / link).read_bytes())) for link in links}
    own = sizes.pop("course_kinds.js") + sizes.pop("course_kinds.css")
    # The page of every type: the rest within the budget, and the two files of the rarer types small.
    assert sum(sizes.values()) < MOST_KB * 1000
    assert own < 3000


def test_the_list_of_exercises_costs_only_its_own_pages(out: Path, tmp_path: Path) -> None:
    page = (out / "blocks" / "one" / "en.html").read_text(encoding="utf-8")
    assert "course_results.js" not in page
    assert len(gzip.compress((out / "course_results.js").read_bytes())) < 1500


def test_the_theme_switch_speaks_the_language_of_the_page(out: Path) -> None:
    page = (out / "tree.uk.html").read_text(encoding="utf-8")
    assert "<legend>Тема</legend>" in page
    assert '<input type="radio" name="ui-theme" value="dark"> Темна</label>' in page


@pytest.mark.parametrize(
    "name", sorted(file.name for file in Path(course_site.__file__).parent.glob("course*.css"))
)
def test_the_style_of_the_course_has_no_colour_of_its_own(name: str) -> None:
    style = Path(course_site.__file__).with_name(name).read_text(encoding="utf-8")
    rules = re.sub(r"/\*.*?\*/", "", style, flags=re.DOTALL)
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|hsl|oklch|oklab)a?\(", rules)


def test_a_changed_file_of_the_kit_stops_the_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = tmp_path / "course_ui"
    _ = shutil.copytree(course_site.KIT, kit)
    monkeypatch.setattr(course_site, "KIT", kit)
    with (kit / "ui.css").open("a", encoding="utf-8") as file:
        _ = file.write("a { color: red }")
    write_course(tmp_path / "demo", manifest("demo", block("one")))
    with pytest.raises(SystemExit, match="ui.css: not the file of evocaslab/ui v"):
        _ = course_site.build_site(tmp_path / "demo", tmp_path / "site")
