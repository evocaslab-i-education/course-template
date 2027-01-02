"""Blocks of a course that is not public: declared and named everywhere, with no link and none of its text."""

import json
import re
import sys
from pathlib import Path
from unittest.mock import MagicMock
from urllib.error import HTTPError

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "template" / "tools"))

import course
import course_map
import course_site
import course_sources
import course_study
from test_course_links import GIT, block, change, commit, consumer, errors_of, manifest, remotes, write_course

__all__ = ["remotes"]

SECRET = "The hidden sentence of the closed course."
SOON = {"en": "not public yet", "uk": "ще не публічний"}
PUBLIC = (
    "language: uk\nvisibility: public\nrepository: acme/demo\nsite: https://example.org/\n"
    "title: {uk: Демо, en: Demo}\ndescription: {uk: Про, en: About}\n"
)
# What the closed course keeps to itself: a block that nobody uses, a link, a change.
CLOSED = (
    block("what-is-git")
    + block(
        "first-commit",
        "what-is-git",
        ", see: [{ref: 'skill:s', title: {en: Inner link, uk: Н}, url: 'https://inner.example/'}]",
    )
    + block("unused")
)


def publish(remotes: Path, *, public: bool, blocks: str = CLOSED) -> str:
    """Commit the shared course and return its commit; a closed one names no licence either."""
    root = remotes / f"{GIT}.git"
    head = "visibility: public\nlicence: CC-BY-SA-4.0\nauthors: Acme\n" if public else ""
    write_course(root, manifest("git-course", blocks, head=head))
    for file in root.glob("blocks/*/*.md"):
        text = file.read_text(encoding="utf-8")
        _ = file.write_text(f"{text}\n{SECRET}\n", encoding="utf-8")
    return commit(root)


@pytest.fixture
def demo(tmp_path: Path, remotes: Path) -> Path:
    """A public course whose block and path use a closed one, locked."""
    root = consumer(tmp_path / "demo", publish(remotes, public=False))
    change(root, "language: uk\n", PUBLIC)
    course_sources.write_lock(root)
    return root


def all_text(folder: Path) -> str:
    """Return every file that the site publishes, as one text."""
    files = [file for file in folder.rglob("*") if file.is_file() and file.suffix != ".zip"]
    return "\n".join(file.read_text(encoding="utf-8", errors="replace") for file in files)


def box_of(root: Path, lang: str) -> str:
    return (root / "blocks" / "own" / f"{lang}.md").read_text(encoding="utf-8").split("\n")[2]


def test_a_public_course_may_need_a_closed_one_and_names_it_without_a_link(demo: Path) -> None:
    assert errors_of(demo) == []
    assert box_of(demo, "en") == f"> **You need first:** first-commit EN ({SOON['en']})."
    assert box_of(demo, "uk") == f"> **Спочатку потрібно:** first-commit UK ({SOON['uk']})."


def test_a_link_to_a_closed_course_in_the_box_is_refused(demo: Path) -> None:
    file = demo / "blocks" / "own" / "en.md"
    text = file.read_text(encoding="utf-8")
    linked = text.replace("first-commit EN (not public yet)", "[first-commit EN](https://github.com/x)")
    _ = file.write_text(linked, encoding="utf-8")
    assert "own/en.md: stale 'you need first' box" in errors_of(demo)


def test_the_lock_keeps_only_what_the_course_shows_of_a_closed_one(demo: Path) -> None:
    text = (demo / "course.lock.json").read_text(encoding="utf-8")
    (source,) = json.loads(text)["sources"].values()
    assert {entry["id"] for entry in source["blocks"]} == {"what-is-git", "first-commit"}
    assert "unused" not in text
    assert "inner" not in text.lower()
    assert course_sources.lock_is_current(demo)


def test_a_closed_block_that_the_lock_lacks_says_what_to_run(demo: Path) -> None:
    change(demo, "blocks: [git:first-commit, own]", "blocks: [git:first-commit, git:unused, own]")
    expected = "path standard: unknown block git:unused, or not in the lock yet: run `course.py lock`"
    assert expected in errors_of(demo)
    course_sources.write_lock(demo)
    assert errors_of(demo) == []


@pytest.mark.parametrize("strict", [False, True])
def test_the_site_names_a_closed_block_and_publishes_nothing_of_it(
    demo: Path, strict: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    out = demo / "build" / "site"
    _ = course_site.build_site(demo, out, strict=strict)
    assert "no access" not in capsys.readouterr().err
    shown = all_text(out)
    assert SECRET not in shown
    assert f"github.com/{GIT}" not in shown
    assert not (out / "shared").exists()
    for lang, soon in SOON.items():
        for page in ("index.{}.html", "tree.{}.html", "blocks/own/{}.html"):
            text = (out / page.format(lang)).read_text(encoding="utf-8")
            assert re.search(rf"<a[^>]*>first-commit {lang.upper()}</a> <small>\({soon}\)</small>", text), (
                page
            )
            assert 'href=""' not in text, page
            assert 'href="../../"' not in text, page


def test_start_leads_to_a_block_that_opens(demo: Path) -> None:
    out = demo / "build" / "site"
    _ = course_site.build_site(demo, out)
    index = (out / "index.en.html").read_text(encoding="utf-8")
    assert '<a id="go" class="button" href="blocks/own/en.html">' in index
    tree = (out / "tree.en.html").read_text(encoding="utf-8")
    assert re.search(r'<p id="start">[^<]*<a href="blocks/own/en.html">', tree)


def test_tree_json_has_no_address_for_a_closed_block(demo: Path) -> None:
    out = demo / "build" / "site"
    _ = course_site.build_site(demo, out)
    tree = json.loads((out / "tree.json").read_text(encoding="utf-8"))
    assert tree["format"] == "course-tree/1"
    urls = {node["id"]: node["url"] for node in tree["nodes"]}
    assert urls["git-course:first-commit"] == urls["git-course:what-is-git"] == {}
    assert set(urls["own"]) == {"uk", "en"}
    assert tree["paths"][0]["blocks"] == ["git-course:first-commit", "own"]


def test_the_packs_hold_nothing_of_a_closed_block(demo: Path, tmp_path: Path) -> None:
    packs = tmp_path / "packs"
    courses = course_map.load_all(demo)
    _ = course_study.write_packs(demo, courses, packs, course_study.Wanted("", "", "en"))
    text = all_text(packs)
    assert SECRET not in text
    assert "Body of first-commit" not in text
    assert f"github.com/{GIT}" not in text
    assert "first-commit EN (not public yet)" in (packs / "index.md").read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="cannot read"):
        _ = course_study.write_packs(demo, courses, packs, course_study.Wanted("git:first-commit", "", "en"))


def test_the_link_comes_when_the_pin_moves_to_a_public_version(demo: Path, remotes: Path) -> None:
    opened = publish(remotes, public=True)
    course_sources.pin(demo, "git", opened)
    assert box_of(demo, "en") == (
        f"> **You need first:** [first-commit EN](https://github.com/{GIT}/blob/{opened}/blocks/first-commit/en.md)."
    )
    out = demo / "build" / "site"
    _ = course_site.build_site(demo, out)
    assert SECRET in all_text(out / "shared")


def test_a_public_course_shows_its_own_blocks_and_only_names_those_of_a_closed_one(
    tmp_path: Path, remotes: Path
) -> None:
    """Of three linked courses two are public: own -> git (public) -> tools (closed)."""
    tools = remotes / "acme/tools-course.git"
    write_course(tools, manifest("tools-course", block("shell")))
    file = tools / "blocks" / "shell" / "en.md"
    _ = file.write_text(f"{file.read_text('utf-8')}\n{SECRET}\n", encoding="utf-8")
    uses = f"uses:\n  tools: {{repo: acme/tools-course, commit: {commit(tools)}}}\n"
    shared = remotes / f"{GIT}.git"
    head = f"visibility: public\nlicence: CC-BY-SA-4.0\nauthors: Acme\n{uses}"
    write_course(shared, manifest("git-course", block("first-commit", "tools:shell"), head=head))
    text = shared / "blocks" / "first-commit" / "en.md"
    _ = text.write_text(f"{text.read_text('utf-8')}\nAn open sentence.\n", encoding="utf-8")
    root = consumer(tmp_path / "demo", commit(shared))
    change(root, "language: uk\n", PUBLIC)
    course_sources.write_lock(root)
    assert errors_of(root) == []
    out = root / "build" / "site"
    _ = course_site.build_site(root, out, strict=True)
    shown = all_text(out)
    assert "An open sentence." in shown
    assert SECRET not in shown
    assert "github.com/acme/tools-course" not in shown
    (page,) = out.glob("shared/*/first-commit/en.html")
    assert re.search(r"shell EN(</a>)? (<small>)?\(not public yet\)", page.read_text(encoding="utf-8"))


def answers(monkeypatch: pytest.MonkeyPatch, closed: str) -> MagicMock:
    """Let every address open but those that hold `closed`, which answer 404; return the opener."""

    def opened(request: MagicMock, timeout: int) -> MagicMock:  # noqa: ARG001 - as urlopen
        if closed in request.full_url:
            raise HTTPError(request.full_url, 404, "Not Found", MagicMock(), None)
        answer = MagicMock()
        answer.__enter__.return_value.url = request.full_url
        return answer

    opener = MagicMock(side_effect=opened)
    monkeypatch.setattr("urllib.request.urlopen", opener)
    return opener


@pytest.mark.parametrize("hidden", ["acme/demo", GIT])
def test_a_declared_public_course_that_answers_404_fails_only_online(
    tmp_path: Path,
    remotes: Path,
    hidden: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    blocks = block("what-is-git") + block("first-commit", "what-is-git")
    root = consumer(tmp_path / "demo", publish(remotes, public=True, blocks=blocks))
    change(root, "language: uk\n", PUBLIC)
    course_sources.write_lock(root)
    opener = answers(monkeypatch, hidden)
    assert errors_of(root) == []
    _ = course_site.build_site(root, root / "build" / "site")
    opener.assert_not_called()
    assert course.main(["--root", str(root), "links"]) == 1
    told = capsys.readouterr()
    assert f"https://github.com/{hidden}" in told.out + told.err
    assert "declared public" in told.out + told.err


def test_the_online_check_does_not_ask_for_a_closed_course(
    demo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opener = answers(monkeypatch, GIT)
    assert course.main(["--root", str(demo), "links"]) == 0
    assert [call.args[0].full_url for call in opener.call_args_list] == ["https://github.com/acme/demo"]
