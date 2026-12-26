"""The answer log in the browser: the node tests, and the box that every page has for it."""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_site
from test_course_links import block, manifest, write_course


@pytest.mark.parametrize(
    "name", ["live.test.js", "progress.test.js", "results.test.js", "schedule.test.js", "updates.test.js"]
)
def test_the_scripts_in_node(name: str) -> None:
    done = subprocess.run(
        ["node", "--test", str(Path(__file__).with_name(name))],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_every_page_can_export_and_import(tmp_path: Path) -> None:
    write_course(tmp_path / "demo", manifest("demo", block("one")))
    _ = course_site.build_site(tmp_path / "demo", tmp_path / "site")
    assert (tmp_path / "site" / "course_progress.js").is_file()
    assert (tmp_path / "site" / "course_live.js").is_file()
    for name in ("index.en.html", "tree.en.html", "blocks/one/en.html"):
        page = (tmp_path / "site" / name).read_text(encoding="utf-8")
        assert '<section id="progress"' in page, name
        assert 'type="file" accept=".json,application/json"' in page, name
        assert "course_live.js" not in page, f"{name}: loaded only when a learning system opened the site"
        assert page.index("course_progress.js") < page.index('course.js"'), name
        assert "data-live-about=" in page, name
    names = (tmp_path / "site" / "quizzed.en.js").read_text(encoding="utf-8")
    assert 'window.courseBlockNames = ["demo/one"];' in names, "which answers are of this course"
    page = (tmp_path / "site" / "blocks" / "one" / "uk.html").read_text(encoding="utf-8")
    assert "Мій поступ" in page
    assert "приватне вікно" in page
