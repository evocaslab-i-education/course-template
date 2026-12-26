"""`moved`: a block that went to another course keeps the marks that learners have under its old name."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_check
import course_map
import course_site
import course_sources
import course_tree
from test_course_links import (
    GIT,
    SHARED_HEAD,
    block,
    change,
    commit,
    consumer,
    git,
    manifest,
    pinned,
    remotes,
    write_course,
)

__all__ = ["pinned", "remotes"]

MOVED = "moved: {first: 'git:first-commit'}\n"
FIRST = "git-course/first-commit"


def locked(root: Path, sha: str, head: str = MOVED) -> Path:
    """Write the course `demo`, which uses the shared one, with its lock."""
    _ = consumer(root, sha, head=head)
    course_sources.write_lock(root)
    return root


@pytest.fixture
def demo(tmp_path: Path, pinned: str) -> Path:
    """A course whose block `first` became `first-commit` of the shared course."""
    return locked(tmp_path / "demo", pinned)


def errors_of(root: Path) -> list[str]:
    return [e for e in course_check.check(root)[0] if "folder is not in course.yaml" not in e]


def names_of(root: Path) -> dict[str, list[str]]:
    """Return the earlier names in tree.json by the name that progress is kept under now."""
    tree = course_tree.tree_data(course_map.load_all(root), lambda _node, _lang: "")
    return {node["progress"]: node["was"] for node in tree["nodes"]}


def test_a_moved_block_counts_under_its_old_name(demo: Path) -> None:
    assert errors_of(demo) == []
    assert names_of(demo) == {
        "git-course/what-is-git": [],
        FIRST: ["demo/first"],
        "demo/own": [],
    }


def test_every_page_and_the_tree_know_the_old_name(demo: Path) -> None:
    out = demo / "build" / "site"
    _ = course_site.build_site(demo, out)
    pages = [file for file in out.rglob("en.html") if f'id="mark-done" data-block="{FIRST}"' in file.read_text()]
    assert len(pages) == 1
    marked = f'data-block="{FIRST}" data-was="demo/first"'
    assert marked in pages[0].read_text(encoding="utf-8")
    for name in ("tree.en.html", "index.en.html"):
        assert 'data-was="demo/first"' in (out / name).read_text(encoding="utf-8")
    nodes = json.loads((out / "tree.json").read_text(encoding="utf-8"))["nodes"]
    assert [node["was"] for node in nodes if node["progress"] == FIRST] == [["demo/first"]]


def test_the_old_names_of_a_renamed_course_count_too(tmp_path: Path, pinned: str) -> None:
    root = locked(tmp_path / "demo", pinned, "aliases: [old-demo]\n" + MOVED)
    assert names_of(root)[FIRST] == ["demo/first", "old-demo/first"]


def test_a_block_that_came_back_counts_under_the_shared_name(tmp_path: Path) -> None:
    root = tmp_path / "demo"
    write_course(root, manifest("demo", block("first"), head="moved: {git-course/first-commit: first}\n"))
    assert errors_of(root) == []
    assert names_of(root) == {"demo/first": [FIRST]}


def test_a_moved_name_is_not_lost(tmp_path: Path, pinned: str) -> None:
    root = tmp_path / "demo"
    write_course(root, manifest("demo", block("first") + block("own")))
    _ = commit(root)
    _ = git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    assert errors_of(locked(root, pinned)) == []
    change(root, MOVED, "")
    assert [e for e in errors_of(root) if e.startswith("first: gone from course.yaml")]


def test_a_move_that_was_published_stays(demo: Path) -> None:
    head = "moved: {first: 'git:first-commit', old-course/own: own}\n"
    change(demo, MOVED, head)
    _ = commit(demo)
    _ = git(demo, "update-ref", "refs/remotes/origin/main", "HEAD")
    assert errors_of(demo) == []
    change(demo, head, MOVED)
    assert errors_of(demo) == ["old-course/own: gone from `moved` of course.yaml; learners' marks need it"]


def test_a_move_can_be_undone(tmp_path: Path) -> None:
    """The shared name is in use again, so its entry goes."""
    root = tmp_path / "demo"
    write_course(root, manifest("demo", block("own"), head="moved: {old-course/own: own}\n"))
    _ = commit(root)
    _ = git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    write_course(root, manifest("old-course", block("own"), head="aliases: [demo]\n"))
    assert errors_of(root) == []


@pytest.mark.parametrize(
    ("moved", "error"),
    [
        ("[first]", "moved is not a map of an old name to a block"),
        ("{First: 'git:first-commit'}", "moved: not `<block>` or `<course>/<block>`: 'First'"),
        ("{first: 'git:first-commit?lang=en'}", "moved first: not `<alias>:<block>`: 'git:first-commit?lang=en'"),
        ("{first: [x]}", "moved first: not `<alias>:<block>`: ['x']"),
        ("{first: 'git:ghost'}", "moved first: unknown block git:ghost"),
        ("{first: 'other:first-commit'}", "moved first: unknown block other:first-commit"),
        ("{first: own}", "moved first: own is a block of this course; add first to its `aliases`"),
        ("{own: 'git:first-commit'}", "moved name own is used by a block"),
        ("{demo/first: 'git:first-commit'}", "moved demo/first: a name of this course; write only first"),
        ("{git-course/first-commit: own}", "moved name git-course/first-commit is used by a block"),
        (
            "{first: 'git:first-commit', git-course/old: first}",
            "moved git-course/old: first is moved too; name the block where the marks count now",
        ),
    ],
)
def test_a_wrong_move_is_refused(demo: Path, moved: str, error: str) -> None:
    change(demo, MOVED, f"moved: {moved}\n")
    assert errors_of(demo) == [f"course.yaml: {error}"]


def test_a_name_is_not_moved_and_retired(demo: Path) -> None:
    change(demo, MOVED, MOVED + "retired: [first]\n")
    assert errors_of(demo) == ["course.yaml: first is both moved and retired"]


def test_a_block_that_moved_on_is_named_at_its_last_place(tmp_path: Path, remotes: Path) -> None:
    base = remotes / "acme/base.git"
    write_course(base, manifest("base", block("commit"), head=SHARED_HEAD))
    uses = f"uses:\n  base: {{repo: acme/base, commit: {commit(base)}}}\n"
    shared = remotes / f"{GIT}.git"
    head = SHARED_HEAD + uses + "moved: {old-commit: 'base:commit'}\n"
    write_course(shared, manifest("git-course", block("first-commit"), head=head))
    root = locked(tmp_path / "demo", commit(shared), "moved: {first: 'git:old-commit'}\n")
    assert errors_of(root) == [
        "course.yaml: moved first: git:old-commit moved on to block commit of base; name that one"
    ]


def test_a_loop_across_courses_is_refused(tmp_path: Path, remotes: Path) -> None:
    old = remotes / "acme/demo.git"
    write_course(old, manifest("demo", block("first"), head=SHARED_HEAD))
    uses = f"uses:\n  demo: {{repo: acme/demo, commit: {commit(old)}}}\n"
    shared = remotes / f"{GIT}.git"
    head = SHARED_HEAD + uses + "moved: {taken: 'demo:first'}\n"
    write_course(shared, manifest("git-course", block("first-commit"), head=head))
    root = locked(tmp_path / "demo", commit(shared), "moved: {first: 'git:taken'}\n")
    assert errors_of(root) == ["course.yaml: moved first: a loop: git:taken moved back to this course"]


def test_a_move_of_a_used_course_counts(tmp_path: Path, remotes: Path) -> None:
    """The lock keeps `moved`, but another course cannot claim the marks of a third one."""
    base = remotes / "acme/base.git"
    write_course(base, manifest("base", block("commit"), head=SHARED_HEAD))
    uses = f"uses:\n  base: {{repo: acme/base, commit: {commit(base)}}}\n"
    shared = remotes / f"{GIT}.git"
    head = SHARED_HEAD + uses + "moved: {old-commit: 'base:commit', demo/own: first-commit}\n"
    write_course(shared, manifest("git-course", block("first-commit", "base:commit"), head=head))
    root = locked(tmp_path / "demo", commit(shared), "")
    assert errors_of(root) == []
    assert names_of(root) == {"base/commit": ["git-course/old-commit"], FIRST: [], "demo/own": []}
