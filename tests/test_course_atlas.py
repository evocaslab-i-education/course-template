"""The tree drawn by Atlas: what it is asked, how its picture enters the page, and how the program is obtained.

A stand-in writes SVG in the form of `evocaslab-atlas render --links`; with COURSE_ATLAS set, the real one draws too.
"""

import hashlib
import http.client
import io
import json
import os
import re
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_atlas
import course_site
from conftest import REAL, STAND_IN, stand_in
from test_course_links import block, demo, manifest, pinned, remotes, write_course

__all__ = ["demo", "pinned", "remotes"]

PIN = course_atlas.PIN


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """The core `one` <- `two`, and the optional `extra`, which needs `one` and is useful from both."""
    when = "{uk: Коли, en: When}"
    moments = f"{{block: one, when: {when}}}, {{block: two, when: {when}}}"
    extra = block("extra", "one", f", importance: optional, needed_by: [{moments}]")
    write_course(tmp_path / "demo", manifest("demo", block("one") + block("two", "one") + extra))
    return tmp_path / "demo"


def picture(root: Path, lang: str = "en") -> str:
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    page = (out / f"tree.{lang}.html").read_text(encoding="utf-8")
    # The icons of the header stand before the drawing.
    drawing = page[page.index('<div class="drawing"') :]
    return drawing[drawing.index("<svg ") : drawing.index("</svg>")]


@pytest.mark.parametrize(
    "program",
    ["stand-in", pytest.param(REAL, marks=pytest.mark.skipif(not REAL, reason="no COURSE_ATLAS"))],
)
def test_atlas_draws_the_boxes_of_the_page(
    root: Path, tmp_path: Path, program: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COURSE_ATLAS", stand_in(tmp_path) if program == "stand-in" else program)
    svg = picture(root, "uk")
    assert 'aria-hidden="true"' in svg[: svg.index(">")]
    assert "role=" not in svg
    assert "aria-label" not in svg
    boxes = re.findall(r'<a href="([^"]+)" tabindex="-1" class="([^"]+)" data-block="([^"]+)">', svg)
    assert sorted(boxes) == [
        ("blocks/extra/uk.html", "box optional", "demo/extra"),
        ("blocks/one/uk.html", "box", "demo/one"),
        ("blocks/two/uk.html", "box", "demo/two"),
    ]
    assert svg.count("<a ") == svg.count('<text class="mark"') == len(boxes)
    assert "необов" in svg


def test_a_line_is_dashed_only_where_nothing_is_needed(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COURSE_ATLAS", stand_in(tmp_path))
    lines = re.findall(r' d="(b[^"]+)"', picture(root))
    # b1 is `one`, b2 `two`, b3 `extra`. `extra` needs `one`, which also makes it useful: one solid line.
    assert sorted(lines) == ["b1 b2 False", "b1 b3 False", "b2 b3 True"]


def test_a_block_of_another_course_is_marked(
    demo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COURSE_ATLAS", stand_in(tmp_path))
    svg = picture(demo)
    assert svg.count('class="box linked"') == len(("what-is-git", "first-commit"))
    assert 'class="box" data-block="demo/own"' in svg


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("#!{python}\nimport sys\nsys.exit('no such option')\n", "Atlas failed: no such option"),
        ("#!{python}\nprint('<svg></svg>')\n", "a form that the tool does not know"),
        (STAND_IN.replace("<a href", "<b href"), "a form that the tool does not know"),
    ],
)
def test_a_broken_atlas_stops_the_build(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str, expected: str
) -> None:
    monkeypatch.setenv("COURSE_ATLAS", stand_in(tmp_path, text))
    with pytest.raises(SystemExit, match=expected):
        _ = picture(root)


def test_a_named_program_that_is_not_there_stops_the_build(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COURSE_ATLAS", "/nowhere/atlas")
    with pytest.raises(SystemExit, match="COURSE_ATLAS: no such file"):
        _ = course_atlas.atlas()


@pytest.fixture
def release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """A pinned release for this machine; the list holds the addresses that were read."""
    name = "evocaslab-atlas-x86_64-unknown-linux-musl-v9.9.9"
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        info = tarfile.TarInfo(f"{name}/evocaslab-atlas")
        info.size = len(b"program")
        tar.addfile(info, io.BytesIO(b"program"))
    digest = hashlib.sha256(data.getvalue()).hexdigest()
    pin = {"source": "acme/atlas", "version": "9.9.9", "archives": {"x86_64-unknown-linux-musl": digest}}
    _ = (tmp_path / "pin.json").write_text(json.dumps(pin), encoding="utf-8")
    monkeypatch.setattr(course_atlas, "PIN", tmp_path / "pin.json")
    monkeypatch.setattr(course_atlas.platform, "system", lambda: "Linux")
    monkeypatch.setattr(course_atlas.platform, "machine", lambda: "x86_64")
    read: list[str] = []

    def download(address: str) -> bytes:
        read.append(address)
        return data.getvalue()

    monkeypatch.setattr(course_atlas, "download", download)
    return read


def test_the_pinned_release_is_downloaded_once(release: list[str]) -> None:
    program = course_atlas.atlas()
    assert program is not None
    assert program.read_bytes() == b"program"
    assert os.access(program, os.X_OK)
    assert course_atlas.atlas() == program
    assert release == [
        "https://github.com/acme/atlas/releases/download/v9.9.9/"
        "evocaslab-atlas-x86_64-unknown-linux-musl-v9.9.9.tar.gz"
    ]


@pytest.mark.usefixtures("release")
def test_an_archive_that_is_not_the_pinned_one_stops_the_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(course_atlas, "download", lambda _: b"other")
    with pytest.raises(SystemExit, match="not the archive that"):
        _ = course_atlas.atlas()
    assert not (tmp_path / "cache").exists()


@pytest.mark.usefixtures("release")
def test_without_a_network_only_a_deploy_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(_: str) -> bytes:
        message = "no route"
        raise OSError(message)

    monkeypatch.setattr(course_atlas, "download", fail)
    assert course_atlas.atlas() is None
    assert "drawn without Atlas" in capsys.readouterr().err
    with pytest.raises(SystemExit, match="cannot download"):
        _ = course_atlas.atlas(strict=True)


@pytest.mark.usefixtures("release")
def test_a_cut_download_is_a_warning_and_fails_only_a_deploy(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def cut(_: str) -> bytes:
        raise http.client.IncompleteRead(b"half")

    monkeypatch.setattr(course_atlas, "download", cut)
    assert course_atlas.atlas() is None
    assert "drawn without Atlas" in capsys.readouterr().err
    with pytest.raises(SystemExit, match="cannot download"):
        _ = course_atlas.atlas(strict=True)


@pytest.mark.usefixtures("release")
def test_a_machine_without_an_archive_draws_by_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(course_atlas.platform, "system", lambda: "Windows")
    assert course_atlas.atlas(strict=True) is None


def test_the_pin_names_a_release_and_every_target() -> None:
    pin = json.loads(PIN.read_text(encoding="utf-8"))
    assert pin["source"] == "evocaslab/atlas"
    assert re.fullmatch(r"\d+\.\d+\.\d+", pin["version"])
    assert pin["archives"].keys() == set(course_atlas.TARGETS.values())


@pytest.mark.usefixtures("release")
def test_a_page_has_the_own_drawing_when_the_download_fails(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_: str) -> bytes:
        message = "no route"
        raise OSError(message)

    monkeypatch.setattr(course_atlas, "download", fail)
    assert 'class="lines"' in picture(root)


def test_no_id_stands_twice_on_the_tree_page(root: Path, drawn_by: str) -> None:
    svg = picture(root)
    assert ('class="lines"' in svg) == (drawn_by == "own")
    page = (root / "build" / "site" / "tree.en.html").read_text(encoding="utf-8")
    ids = re.findall(r'\sid="([^"]*)"', page)
    assert "tree" in ids
    assert len(ids) == len(set(ids))


def test_only_the_optional_block_has_the_word_and_the_other_shape(root: Path, drawn_by: str) -> None:
    svg = picture(root)
    boxes = re.findall(r'class="box([^"]*)" data-block="([^"]+)">(.*?)</a>', svg, re.DOTALL)
    noted = [name for _, name, content in boxes if '<text class="note"' in content]
    corners = {name: re.findall(r'<rect [^>]*rx="([0-9.]+)"', content) for _, name, content in boxes}
    assert noted == [name for kind, name, _ in boxes if "optional" in kind] == ["demo/extra"]
    if drawn_by != "own":
        assert corners["demo/extra"] != corners["demo/one"] == corners["demo/two"]
    # The dashed edge of the style, for both drawings.
    style = (root / "build" / "site" / "course_tree.css").read_text(encoding="utf-8")
    assert re.search(r"\.box\.optional rect \{[^}]*stroke-dasharray", style)
