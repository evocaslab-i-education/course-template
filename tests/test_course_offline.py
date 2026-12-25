"""The site without a network: the zip reads from a disk and the search has every block."""

import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_site
from test_course_links import block, manifest, write_course
from test_course_quiz import QUIZ

# What a page loads by itself; a link that the reader follows may leave the site.
LOADED = re.compile(r'<(?:link rel="stylesheet" href|script src|img src)="([^"]+)"')
LINKED = re.compile(r'<a href="([^"]+)"')


@pytest.fixture
def out(tmp_path: Path) -> Path:
    """The built site of a course with two blocks, one with a quiz."""
    write_course(tmp_path / "demo", manifest("demo", block("one") + block("two")))
    quiz = tmp_path / "demo" / "blocks" / "one" / "quiz.yaml"
    _ = quiz.write_text(QUIZ.replace("    section: 1\n", ""), encoding="utf-8")
    _ = course_site.build_site(tmp_path / "demo", tmp_path / "site")
    return tmp_path / "site"


@pytest.fixture
def unpacked(out: Path, tmp_path: Path) -> Path:
    with zipfile.ZipFile(out / "offline.zip") as archive:
        archive.extractall(tmp_path / "disk")
    return tmp_path / "disk" / "demo"


def test_no_page_of_the_zip_needs_the_network(unpacked: Path) -> None:
    pages = list(unpacked.rglob("*.html"))
    assert len(pages) > 5
    for file in pages:
        text = file.read_text(encoding="utf-8")
        for address in LOADED.findall(text):
            assert (file.parent / address).is_file(), f"{file.name} loads {address}"
        for address in LINKED.findall(text):
            path = address.partition("#")[0]
            if path and not path.startswith("https://"):
                assert (file.parent / path).is_file(), f"{file.name} links to {address}"
    for style in unpacked.rglob("*.css"):
        assert not re.search(r"@import|url\(\s*['\"]?(?:https?:)?//", style.read_text("utf-8"))


def test_only_the_online_site_offers_the_zip(out: Path, unpacked: Path) -> None:
    for name in ("index.html", "index.en.html", "index.uk.html"):
        assert 'href="offline.zip"' in (out / name).read_text(encoding="utf-8")
        assert "offline.zip" not in (unpacked / name).read_text(encoding="utf-8")


def test_the_same_site_gives_the_same_zip(out: Path, tmp_path: Path) -> None:
    _ = course_site.build_site(tmp_path / "demo", tmp_path / "again")
    assert (tmp_path / "again" / "offline.zip").read_bytes() == (out / "offline.zip").read_bytes()


def test_the_index_has_every_block_in_each_language(out: Path) -> None:
    for lang in ("uk", "en"):
        script = (out / f"search.{lang}.js").read_text(encoding="utf-8")
        entries = json.loads(script.removeprefix("window.courseSearch = ").removesuffix(";\n"))
        assert [url for _, url, _ in entries] == [f"blocks/one/{lang}.html", f"blocks/two/{lang}.html"]
        assert all(title and text and "<" not in title for title, _, text in entries)


def test_the_search_in_node() -> None:
    done = subprocess.run(
        ["node", "--test", str(Path(__file__).with_name("search.test.js"))],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
