"""`pictures.yaml` (pictures/1): what `check` refuses and the pictures of a block page."""

import gzip
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_architecture
import course_check
import course_pictures
import course_site
import course_study
from conftest import REAL, stand_in
from test_course_links import block, manifest, write_course

SMALL = """format: pictures/1
pictures:
  - id: push
    words: {en: "Two <b>places</b>.", uk: "Два місця."}
    elements:
      - {id: here, shape: state, name: {en: "Your computer", uk: "Ваш комп'ютер"}}
      - {id: main, parent: here, name: {en: "a <b>", uk: "гілка"}}
      - {id: far, shape: terminal, icon: globe, name: {en: "GitHub", uk: "GitHub"}}
    relations:
      - {from: main, to: far, label: {en: "git push", uk: "git push"}}
      - {from: far, to: main, async: true, kind: bad}
"""
ASK = "\n\n[How a commit *travels*](pictures.yaml#push)\n\nAfter it.\n"
# Answers in the form of `evocaslab-atlas render` (0.2.0), and refuses the word "refuse me".
PICTURE = """#!{python}
import json, sys
from pathlib import Path
root = Path(sys.argv[3])
if sys.argv[2] == "tree":
    boxes = "".join(f'<g id="t/{{f.stem}}" data-n="{{f.stem}}"><a href="x"><rect x="1" y="1" width="9" height="9"/></a></g>'
                    for f in sorted((root / "elements").glob("*")))
    print('<svg data-atlas="tree" viewBox="0 0 9 9" role="group" aria-label="tree"><title>t</title><desc>d</desc>'
          + boxes + "</svg>")
    sys.exit()
names = [json.loads(f.read_text())["name"] for f in sorted((root / "elements").glob("*"))]
if "refuse me" in names:
    sys.exit("error: no such icon")
import html
width = 9000 if "wide" in names else 300
print(f'<svg data-atlas="p" viewBox="0 0 {{width}} 200" width="1" role="img"><title>t</title><desc>d</desc>'
      '<g class="m-node" role="button" tabindex="0">'
      + "".join(f"<text>{{html.escape(n)}}</text>" for n in names) + "</g></svg>")
"""


def make(tmp_path: Path, pictures: str = SMALL, ask: str = ASK) -> Path:
    root = tmp_path / "demo"
    write_course(root, manifest("demo", block("push") + block("two")))
    folder = root / "blocks" / "push"
    _ = (folder / "pictures.yaml").write_text(pictures, encoding="utf-8")
    for lang in ("en", "uk"):
        with (folder / f"{lang}.md").open("a", encoding="utf-8") as file:
            _ = file.write(ask)
    return root


def errors_of(root: Path) -> list[str]:
    return [error for error in course_check.check(root)[0] if "picture" in error]


def page_of(root: Path, tmp_path: Path, lang: str, name: str = "push") -> str:
    _ = course_site.build_site(root, tmp_path / "site", strict=True)
    return (tmp_path / "site" / "blocks" / name / f"{lang}.html").read_text(encoding="utf-8")


@pytest.fixture(
    params=[
        "stand-in",
        pytest.param("real", marks=pytest.mark.skipif(not REAL, reason="no COURSE_ATLAS")),
    ]
)
def with_atlas(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> str:
    """Draw with a stand-in, and with the real Atlas where there is one."""
    program = REAL if request.param == "real" else stand_in(tmp_path, PICTURE)
    monkeypatch.setenv("COURSE_ATLAS", program)
    return program


def test_architecture_draws_the_pictures_and_check_refuses_an_old_one(
    tmp_path: Path, with_atlas: str
) -> None:
    root = make(tmp_path)
    folder = root / "docs" / "architecture"
    folder.mkdir(parents=True)
    _ = (folder / "pictures.yaml").write_text(SMALL, encoding="utf-8")
    old = "docs/architecture/push.svg: old or missing: run `course architecture`"
    assert old in course_check.check(root)[0]
    assert course_architecture.architecture(root, compare=False) == ([], [])
    assert (folder / "push.svg").read_text(encoding="utf-8").endswith("</svg>\n")
    assert course_architecture.architecture(root, compare=True) == ([], [])
    _ = (folder / "push.svg").write_text("<svg/>\n", encoding="utf-8")
    assert old in course_check.check(root)[0]


def test_architecture_without_a_model_needs_no_atlas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COURSE_ATLAS", str(tmp_path / "absent"))
    assert course_architecture.architecture(tmp_path, compare=True) == ([], [])


def test_a_good_picture_passes(tmp_path: Path, with_atlas: str) -> None:
    assert errors_of(make(tmp_path)) == []


def test_a_page_shows_the_picture_and_its_words(tmp_path: Path, with_atlas: str) -> None:
    root = make(tmp_path)
    page = page_of(root, tmp_path, "en")
    figure = page[page.index('<figure class="picture">') : page.index("</figure>")]
    assert 'role="img" aria-labelledby="p-push-caption" aria-describedby="p-push-words"' in figure
    assert "How a commit <em>travels</em></figcaption>" in figure
    assert '<p id="p-push-words">Two &lt;b&gt;places&lt;/b&gt;.</p>' in figure
    assert "a &lt;b&gt;" in figure
    # Nothing in the picture can be pressed, so the keyboard does not stop in it.
    assert "tabindex" not in figure
    assert 'href="../../course_pictures.css"' in page
    assert "гілка" in page_of(root, tmp_path, "uk")
    assert "course_pictures.css" not in page_of(root, tmp_path, "en", "two")


def test_without_atlas_the_page_shows_the_words(tmp_path: Path) -> None:
    root = make(tmp_path)
    page = page_of(root, tmp_path, "uk")
    figure = page[page.index('<figure class="picture">') : page.index("</figure>")]
    assert '<p id="p-push-words">Два місця.</p>' in figure
    assert "<svg" not in figure
    assert "<details" not in figure
    errors, warnings = course_check.check(root)
    assert not [error for error in errors if "picture" in error]
    assert "push/pictures.yaml: not drawn, there is no Atlas here" in warnings


def test_the_study_pack_says_the_picture_in_words(tmp_path: Path) -> None:
    root = make(tmp_path)
    pack = course_study.pack_text(root, course_check.load_all(root), ("", "push"), "en")
    assert pack is not None
    assert "How a commit *travels*. Two <b>places</b>.\n\nAfter it." in pack
    assert "pictures.yaml" not in pack


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("pictures/1", "pictures/2", "expected `format: pictures/1`"),
        (', uk: "Два місця."', "", "uk"),
        (', uk: "гілка"', "", "uk"),
        ("to: far, label", "to: moon, label", "no element moon"),
        ("shape: terminal", "shape: star", "unknown shape star"),
        ("kind: bad", "kind: odd", "unknown kind odd"),
        ("parent: here", "parent: nowhere", "stands in nowhere"),
        ("id: far", "id: main", "two elements have the id main"),
        ("async: true", "async: 1", "async is true or false"),
        ("icon: globe", "colour: red", "colour"),
        ("pictures:\n", "pictures: [\n", "not YAML"),
    ],
)
def test_check_refuses_a_broken_model(tmp_path: Path, old: str, new: str, problem: str) -> None:
    assert old in SMALL
    found = errors_of(make(tmp_path, SMALL.replace(old, new, 1)))
    assert any(problem in error for error in found), found
    assert all(error.startswith("push/pictures.yaml: ") for error in found)


def test_check_says_what_atlas_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COURSE_ATLAS", stand_in(tmp_path, PICTURE))
    refused = SMALL.replace('uk: "гілка"', 'uk: "refuse me"')
    assert errors_of(make(tmp_path / "a", refused)) == [
        "push/pictures.yaml: push: Atlas refuses it: error: no such icon"
    ]
    (wide,) = errors_of(make(tmp_path / "b", SMALL.replace('uk: "гілка"', "uk: wide")))
    assert "9000 pixels wide in uk, a phone has room for 385" in wide


@pytest.mark.parametrize(
    ("ask", "problem"),
    [
        ("\n", "does not show the picture push"),
        (ASK + ASK, "shows the picture push twice"),
        (ASK + "\n[x](pictures.yaml#pull)\n", "no picture pull in pictures.yaml"),
        (ASK + "\nSee [x](pictures.yaml#push).\n", "a line of its own"),
        ("\n[x](pictures.yaml#push)\nmore text\n", "a line of its own"),
    ],
)
def test_check_compares_the_text_with_the_pictures(tmp_path: Path, ask: str, problem: str) -> None:
    found = errors_of(make(tmp_path, ask=ask))
    assert [error.partition(":")[0] for error in found if problem in error] == [
        "push/uk.md",
        "push/en.md",
    ]


def test_a_fence_that_shows_the_syntax_asks_for_nothing() -> None:
    assert course_pictures.asked(f"```markdown{ASK}```\n") == ([], [])


def test_a_text_that_asks_without_a_file_is_refused(tmp_path: Path) -> None:
    root = make(tmp_path)
    (root / "blocks" / "push" / "pictures.yaml").unlink()
    assert "push/en.md: no picture push in pictures.yaml" in errors_of(root)


def test_a_broken_file_costs_only_the_drawing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make(tmp_path, "format: pictures/1\npictures: []\n")
    _ = course_site.build_site(root, tmp_path / "site")
    page = (tmp_path / "site" / "blocks" / "push" / "en.html").read_text(encoding="utf-8")
    assert "<p>How a commit <em>travels</em></p>" in page
    assert "push/pictures.yaml: no pictures" in capsys.readouterr().err
    with pytest.raises(SystemExit, match="no pictures"):
        _ = course_site.build_site(root, tmp_path / "strict", strict=True)


def test_an_offline_build_asks_for_atlas_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[bool] = []

    def none(*, strict: bool = False) -> None:
        calls.append(strict)

    monkeypatch.setattr(course_site, "atlas", none)
    _ = course_site.build_site(make(tmp_path), tmp_path / "site")
    assert calls == [False]


def test_the_style_costs_little() -> None:
    style = Path(course_site.__file__).with_name("course_pictures.css").read_bytes()
    assert len(gzip.compress(style)) < 1000
    assert not re.search(rb"font-size: \d+px", style)
