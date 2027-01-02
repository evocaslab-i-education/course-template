"""Core and optional blocks: the marks, the order of a path, the tree, the pages and the packs."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_check
import course_exercises
import course_map
import course_site
import course_study

# `remotes` and `pinned`: a shared course at a pin.
from test_course_links import (
    block,
    change,
    commit,
    consumer,
    errors_of,
    manifest,
    pinned,
    remotes,
    write_course,
)

__all__ = ["pinned", "remotes"]

WHEN = "{uk: 'Коли треба <швидше>.', en: 'You need it <faster>.'}"


def optional(*moments: str, when: str = WHEN) -> str:
    """Return the marks of an optional block that the named blocks make useful."""
    entries = ", ".join(f"{{block: {name}, when: {when}}}" for name in moments)
    return f", importance: optional, needed_by: [{entries}]"


def path(*blocks: str, name: str = "standard") -> str:
    return f"\n  - {{id: {name}, title: {{uk: S, en: S}}, blocks: [{', '.join(blocks)}]}}"


def course_at(root: Path, blocks: str, paths: str = "") -> Path:
    write_course(root, manifest("demo", blocks, paths))
    return root


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """The core `one` <- `two` <- `three`, and the optional `extra` (needs `one`), useful from `two` on."""
    blocks = block("one") + block("two", "one") + block("three", "two")
    return course_at(
        tmp_path / "demo", blocks + block("extra", "one", optional("two")), path("one", "two", "three")
    )


def test_a_course_with_an_optional_block_passes(root: Path) -> None:
    errors, warnings = course_check.check(root)
    assert errors == []
    expected = ("not ready for study", "no `skills`", ": teaching ")
    assert not [w for w in warnings if not any(part in w for part in expected)]


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("importance: optional", "importance: nice", "extra: unknown importance nice"),
        (f", needed_by: [{{block: two, when: {WHEN}}}]", "", "extra: optional, but no needed_by"),
        ("needed_by: [", "needed_by: [], old: [", "extra: optional, but no needed_by"),
        ("importance: optional, ", "", "extra: needed_by is for an optional block"),
        ("importance: optional", "importance: core", "extra: needed_by is for an optional block"),
        ("block: two, when", "block: ghost, when", "extra: needed_by: unknown block ghost"),
        ("block: two, when", "block: extra, when", "extra: needed_by: names itself"),
        (", en: 'You need it <faster>.'", "", "extra: needed_by: two: no when.en"),
    ],
)
def test_wrong_marks_are_refused(root: Path, old: str, new: str, expected: str) -> None:
    change(root, old, new)
    assert expected in errors_of(root)


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        (f"when: {WHEN}", "when: soon", "extra: needed_by: two: `when` is not a text per language"),
        (f"when: {WHEN}", "when: {uk: 5, en: [a]}", "extra: needed_by: two: no when.en"),
        (f"[{{block: two, when: {WHEN}}}]", "[two]", "extra: needed_by: not an entry with `block` and `when`: two"),
        (f"[{{block: two, when: {WHEN}}}]", "two", "extra: needed_by: not a list of entries"),
        (f"[{{block: two, when: {WHEN}}}]", "5", "extra: needed_by: not a list of entries"),
        ("block: two, when", "block: 5, when", "extra: needed_by: the block is not an id: 5"),
        ("block: two, when", "when", "extra: needed_by: the block is not an id: None"),
        ("importance: optional", "importance: [optional]", "extra: unknown importance ['optional']"),
    ],
)
def test_a_mark_of_another_form_is_named(root: Path, old: str, new: str, expected: str) -> None:
    change(root, old, new)
    assert expected in errors_of(root)


@pytest.mark.parametrize("marks", ["[two]", "5", "[{block: 5, when: soon}]", "[{block: what-is-git, when: soon}]"])
@pytest.mark.usefixtures("pinned")
def test_a_wrong_mark_in_a_linked_course_does_not_stop_this_one(tmp_path: Path, remotes: Path, marks: str) -> None:
    import course_sources

    shared = remotes / "acme/git-course.git"
    file = shared / "course.yaml"
    text = file.read_text(encoding="utf-8").replace(
        "title: {uk: 'first-commit UK'",
        f"importance: optional, needed_by: {marks}, title: {{uk: 'first-commit UK'",
    )
    _ = file.write_text(text.replace("requires: [what-is-git]", "requires: []"), encoding="utf-8")
    root = consumer(tmp_path / "demo", commit(shared))
    course_sources.write_lock(root)
    # Its own check names the mark; here the block is only shown without it.
    _ = course_site.build_site(root, root / "build" / "site")


def test_a_moment_is_named_once(root: Path) -> None:
    mark = f"{{block: two, when: {WHEN}}}"
    change(root, f"[{mark}]", f"[{mark}, {mark}]")
    assert errors_of(root) == ["extra: needed_by: two stands twice"]


def test_needed_by_names_a_block_of_the_same_course(tmp_path: Path, pinned: str) -> None:
    root = consumer(tmp_path / "demo", pinned)
    change(root, "title: {uk: 'own UK'", f"{optional('git:first-commit')[2:]}, title: {{uk: 'own UK'")
    course_map_errors = errors_of(root)
    assert any("needed_by: git:first-commit is not an id of this course" in e for e in course_map_errors)


def test_a_core_block_cannot_require_an_optional_one(root: Path) -> None:
    change(root, "id: three, kind: lesson, level: 1, requires: [two]", "id: three, kind: lesson, level: 1, requires: [two, extra]")
    assert "three: a core block requires the optional extra" in errors_of(root)


def test_a_core_block_cannot_require_an_optional_one_of_another_course(
    tmp_path: Path, remotes: Path, pinned: str
) -> None:
    import course_sources

    shared = remotes / "acme/git-course.git"
    text = (shared / "course.yaml").read_text(encoding="utf-8")
    mark = optional("what-is-git")[2:]
    _ = (shared / "course.yaml").write_text(
        text.replace("title: {uk: 'first-commit UK'", f"{mark}, title: {{uk: 'first-commit UK'"),
        encoding="utf-8",
    )
    root = consumer(tmp_path / "demo", commit(shared))
    course_sources.write_lock(root)
    assert errors_of(root) == ["own: a core block requires the optional git-course:first-commit"]


def test_an_optional_block_can_be_opened_at_its_moment(tmp_path: Path) -> None:
    blocks = block("one") + block("two", "one") + block("late")
    base = tmp_path / "direct"
    _ = course_at(base, blocks + block("extra", "late", optional("two")))
    problem = "extra: needed_by: at two the learner has not done late, which it requires"
    assert problem in errors_of(base)
    # The same through another optional block.
    through = tmp_path / "through"
    more = block("deep", "late", optional("late")) + block("extra", "deep", optional("two"))
    _ = course_at(through, blocks + more)
    assert errors_of(through) == [problem]
    # An optional requirement alone is no obstacle: it can be opened then, too.
    fine = tmp_path / "fine"
    more = block("deep", "one", optional("one")) + block("extra", "deep, two", optional("two"))
    _ = course_at(fine, blocks + more)
    assert errors_of(fine) == []


def test_a_path_keeps_the_order_of_requires(tmp_path: Path) -> None:
    blocks = block("one") + block("two", "one") + block("three", "two")
    direct = course_at(tmp_path / "direct", blocks, path("two", "one", "three"))
    assert errors_of(direct) == ["path standard: two stands before one, which it requires"]
    # `three` needs `one` through `two`, which this path leaves out.
    through = course_at(tmp_path / "through", blocks, path("three", "one"))
    errors, warnings = course_check.check(through)
    assert errors == ["path standard: three stands before one, which it requires"]
    assert "path standard: required, but not in it: two" in warnings


def test_a_path_without_a_required_block_is_a_warning(tmp_path: Path) -> None:
    blocks = block("one") + block("two", "one") + block("three", "two")
    root = course_at(tmp_path / "demo", blocks, path("three") + path("one", "two", name="short"))
    errors, warnings = course_check.check(root)
    assert errors == []
    assert [line for line in warnings if line.startswith("path")] == [
        "path standard: required, but not in it: one, two"
    ]


def test_needed_by_is_no_order(tmp_path: Path) -> None:
    # `two` makes `extra` useful, and `extra` requires `two`: no cycle.
    blocks = block("two") + block("extra", "two", optional("two"))
    assert errors_of(course_at(tmp_path / "demo", blocks)) == []


def site_of(root: Path) -> Path:
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    return out


def test_the_tree_carries_the_marks(root: Path) -> None:
    tree = json.loads((site_of(root) / "tree.json").read_text(encoding="utf-8"))
    nodes = {node["id"]: node for node in tree["nodes"]}
    assert {name: node["importance"] for name, node in nodes.items()} == {
        "one": "core",
        "two": "core",
        "three": "core",
        "extra": "optional",
    }
    when = {"uk": "Коли треба <швидше>.", "en": "You need it <faster>."}
    assert nodes["extra"]["needed_by"] == [{"block": "two", "when": when}]
    assert nodes["one"]["needed_by"] == []
    # The step comes from `requires` alone.
    assert (nodes["two"]["step"], nodes["extra"]["step"]) == (2, 2)


@pytest.mark.usefixtures("drawn_by")
def test_the_tree_page_shows_an_optional_block_in_text_and_shape(root: Path) -> None:
    page = (site_of(root) / "tree.en.html").read_text(encoding="utf-8")
    drawing, _, visible = page.partition('<div id="tree"')
    assert drawing.count('class="box optional"') == 1
    assert '<text class="note"' in drawing
    assert ">optional</text>" in drawing
    assert drawing.count('class="useful"') == 1
    assert (
        '<span class="ui-badge">Optional</span>'
        " Open it when: You need it &lt;faster&gt;."
        ' (<a href="blocks/two/en.html">two EN</a>)'
    ) in visible
    assert visible.count("data-optional") == 1
    assert 'data-count="Done: core {core} of {cores}, optional {extra}"' in page


def test_a_course_without_optional_blocks_looks_as_before(tmp_path: Path) -> None:
    root = course_at(tmp_path / "demo", block("one") + block("two", "one"), path("one", "two"))
    out = site_of(root)
    pages = "".join(file.read_text(encoding="utf-8") for file in out.rglob("*.en.html"))
    pages += (out / "blocks/one/en.html").read_text(encoding="utf-8")
    assert "ptional" not in pages
    assert "deeper" not in pages
    assert 'data-count="Done: {done} of {all}"' in pages
    assert "ptional" not in (out / "blocks/one/pack.en.md").read_text(encoding="utf-8")


def test_the_page_and_the_pack_of_a_block_name_what_goes_deeper(root: Path) -> None:
    out = site_of(root)
    page = (out / "blocks/two/en.html").read_text(encoding="utf-8")
    assert (
        '<h2>Go deeper (optional)</h2>\n<ul><li><a href="../../blocks/extra/en.html">extra EN</a>:'
        " You need it &lt;faster&gt;.</li></ul>"
    ) in page
    assert "Go deeper" not in (out / "blocks/one/en.html").read_text(encoding="utf-8")
    courses = course_map.load_all(root)
    pack = course_study.pack_text(root, courses, ("", "two"), "en")
    assert pack is not None
    assert "- Go deeper (optional):\n  - **extra EN**: You need it <faster>.\n" in pack


@pytest.mark.parametrize(
    "line",
    [
        "from builtins import sum as total",
        "from done import total",
        "import done as total",
        "class total: ...",
    ],
)
def test_an_import_under_the_name_of_an_exercise_is_a_solution(line: str) -> None:
    stub = 'def total(v):\n    """Exercise 1. Add up."""\n    raise NotImplementedError\n'
    files = {"t.py": f"{stub}\n\n{line}\n".encode()}
    assert course_exercises.solution_problems(files) == ["t.py: defines the exercise function total"]
    other = {"t.py": f"import os.path\nfrom a import b\n\n\n{stub}".encode()}
    assert course_exercises.solution_problems(other) == []
