"""What stands around a block, the versions of a block and the page "What is new"."""

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_changes
import course_check
import course_map
import course_site
import course_sources
from test_course_links import block, commit, manifest, write_course

TEXT = "text: {uk: 'Нове <тут>.', en: 'New <here>.'}"
SECOND = f"{{version: 2, date: 2026-12-10, kind: added, {TEXT}}}"
THIRD = f"{{version: 3, date: 2026-12-20, kind: changed, {TEXT}}}"


def raised(version: int, *entries: str) -> str:
    """Return the keys of a block at a version with these entries."""
    return f", version: {version}, changes: [{', '.join(entries)}]"


def errors_of(root: Path, more: str) -> list[str]:
    write_course(root, manifest("demo", block("one", more=more)))
    return [e for e in course_check.check(root)[0] if "version" in e or "changes" in e]


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("Use `uv run <x>`, then `b`.", "Use <code>uv run &lt;x&gt;</code>, then <code>b</code>."),
        ("One ` alone <b>.", "One ` alone &lt;b&gt;."),
    ],
)
def test_code_in_the_text_of_a_change_is_shown_as_code(text: str, shown: str) -> None:
    change: course_map.Change = {"version": 2, "date": "2026-12-10", "kind": "fix", "text": {"en": text}}
    assert course_changes.change_text(change, "en") == shown


@pytest.mark.parametrize(
    "more", ["", ", version: 1", raised(2, SECOND), raised(3, SECOND, THIRD), raised(3, THIRD, SECOND, SECOND)]
)
def test_a_version_with_its_entries_passes(tmp_path: Path, more: str) -> None:
    assert errors_of(tmp_path, more) == []


@pytest.mark.parametrize(
    ("more", "expected"),
    [
        (", version: 2", "one: version 2 has no entry in `changes`"),
        (raised(3, THIRD), "one: version 2 has no entry in `changes`"),
        (raised(3, SECOND), "one: version 3 has no entry in `changes`"),
        (raised(2, SECOND, THIRD), "the version is not 1 to 2, the block's own: 3"),
        (raised(2, SECOND.replace("added", "news")), "unknown kind news (known: fix, added, changed)"),
        (raised(2, SECOND.replace("2026-12-10", "soon")), "the date is not a day such as 2026-12-25: soon"),
        (raised(2, SECOND.replace("2026-12-10", "'2026-02-30'")), "the date is not a day"),
        (raised(2, SECOND.replace(", en: 'New <here>.'", "")), "changes: no text.en, one line"),
        (raised(2, "soon"), "not an entry with `version`, `date`, `kind` and `text`: soon"),
        (", version: 2, changes: soon", "not an entry with"),
        (raised(3, SECOND.replace("12-10", "12-24"), THIRD), "a later version has an earlier date"),
    ],
)
def test_check_refuses_a_raised_version_without_a_good_entry(tmp_path: Path, more: str, expected: str) -> None:
    assert any(expected in error for error in errors_of(tmp_path, more))
    # And so does the strict build of a site.
    with pytest.raises(SystemExit, match="changes"):
        _ = course_site.build_site(tmp_path, tmp_path / "build" / "site", strict=True)


def test_a_date_is_text_in_the_map_and_in_the_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    head = "licence: CC-BY-4.0\nauthors: Acme\n"
    write_course(tmp_path / "shared", manifest("shared", block("one", more=raised(2, SECOND)), head=head))
    assert course_map.load(tmp_path / "shared")["blocks"][0]["changes"][0]["date"] == "2026-12-10"
    pin = commit(tmp_path / "shared")
    monkeypatch.setattr(course_sources, "fetch", lambda _: tmp_path / "shared")
    found = course_sources.read_source(f"acme/shared@{pin}")
    assert '"date": "2026-12-10"' in json.dumps(found)


@pytest.fixture
def out(tmp_path: Path) -> Path:
    """`one` (version 3) opens five blocks; `last` needs two of them; `alone` nothing."""
    names = [f"b{i}" for i in range(5)]
    blocks = (
        block("one", more=raised(3, SECOND, THIRD))
        + "".join(block(name, "one") for name in names)
        + block("last", "b0, b1")
        + block("alone", more=", minutes: 45")
    )
    write_course(tmp_path / "demo", manifest("demo", blocks))
    _ = course_site.build_site(tmp_path / "demo", tmp_path / "site")
    return tmp_path / "site"


def page_of(out: Path, name: str) -> str:
    return (out / "blocks" / name / "en.html").read_text(encoding="utf-8")


def part(page: str, start: str, end: str) -> str:
    return page[page.index(start) :].partition(end)[0]


def test_a_block_page_shows_what_it_needs_and_opens_without_a_script(out: Path) -> None:
    around = part(page_of(out, "b0"), '<nav class="around"', "</nav>")
    needs, _, rest = around.partition('<div class="here">')
    here, _, opens = rest.partition('<div class="opens">')
    assert '<a href="../../blocks/one/en.html">one EN</a>' in needs
    assert '<a href="../../tree.en.html#block-b0">Show it in the tree</a>' in here
    assert '<a href="../../blocks/last/en.html">last EN</a>' in opens
    ends = part(page_of(out, "b0"), '<section id="opens"', "</section>")
    assert "<h2>What this block opens</h2>" in ends
    assert 'data-now="You can now start"' in ends
    assert 'Also needs: <a href="../../blocks/b1/en.html">b1 EN</a>' in ends


def test_the_map_names_a_few_blocks_and_the_list_at_the_end_all(out: Path) -> None:
    page = page_of(out, "one")
    around = part(page, '<nav class="around"', "</nav>")
    assert "Nothing, you can start right away." in around
    assert around.count("<li data-block=") == 3
    assert '<a href="#opens">All of them, 2 more</a>' in around
    assert part(page, '<section id="opens"', "</section>").count("<li data-block=") == 5
    assert '<section id="opens"' not in page_of(out, "last")
    assert "No further block." in page_of(out, "last")


def test_the_page_of_a_raised_block_holds_its_versions(out: Path) -> None:
    page = page_of(out, "one")
    box = part(page, '<section id="updated"', "</section>")
    assert re.findall(r'<li data-version="(\d)" hidden>', box) == ["3", "2"]
    assert "New &lt;here&gt;." in box
    assert "The block stays done." in box
    history = part(page, '<details class="history">', "</details>")
    assert history.index("Version 3") < history.index("Version 2")
    assert "repeat this part" in history
    assert 'id="updated"' not in page_of(out, "alone")


def test_what_is_new_lists_every_change_by_day(out: Path) -> None:
    page = (out / "news.uk.html").read_text(encoding="utf-8")
    assert re.findall(r'<h2><time datetime="([^"]+)"', page) == ["2026-12-20", "2026-12-10"]
    assert page.count('data-block="demo/one" data-version="') == 2
    assert "Нове &lt;тут&gt;." in page
    for name in ("index.en.html", "tree.en.html"):
        assert 'href="news.en.html">What is new</a>' in (out / name).read_text(encoding="utf-8")


def test_without_a_change_there_is_no_page_of_news(tmp_path: Path) -> None:
    write_course(tmp_path / "demo", manifest("demo", block("one")))
    _ = course_site.build_site(tmp_path / "demo", tmp_path / "site")
    assert not (tmp_path / "site" / "news.en.html").exists()
    assert "news.en.html" not in (tmp_path / "site" / "index.en.html").read_text(encoding="utf-8")


def test_the_scripts_get_the_blocks_in_the_order_of_the_tree(out: Path) -> None:
    text = (out / "blocks.en.js").read_text(encoding="utf-8")
    found = json.loads(text.removeprefix("window.courseBlocks = ").removesuffix(";\n"))
    steps = [entry["names"][0] for entry in found]
    assert steps.index("demo/one") < steps.index("demo/b0") < steps.index("demo/last")
    one = found[steps.index("demo/one")]
    assert one["version"] == 3
    assert [change["version"] for change in one["changes"]] == [3, 2]
    assert found[steps.index("demo/last")]["needs"] == ["demo/b0", "demo/b1"]


@pytest.mark.usefixtures("drawn_by")
def test_the_tree_has_what_the_way_to_a_block_needs(tmp_path: Path) -> None:
    write_course(tmp_path / "demo", manifest("demo", block("one", more=", minutes: 45") + block("two", "one")))
    _ = course_site.build_site(tmp_path / "demo", tmp_path / "site")
    page = (tmp_path / "site" / "tree.en.html").read_text(encoding="utf-8")
    assert page.count('data-block-from="demo/one" data-block-to="demo/two"') == 1
    assert '<li class="ui-card" id="block-two" data-block="demo/two"' in page
    assert '<span class="time">45 min</span>' in page
    # All of it waits for the script; the list stays as it was.
    assert page.count('class="ui-chip way" hidden>') == 2
    assert re.search(r'<section id="panel"[^>]* hidden>', page)
