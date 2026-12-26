"""A name that progress is kept under never vanishes from course.yaml without a word."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_check
from test_course_links import block, change, commit, git, manifest, write_course


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A course on a branch; `origin/main` has the blocks one, two (once `second`) and three (slot `third`)."""
    course = tmp_path / "demo"
    blocks = (
        block("one")
        + block("two", more=", aliases: [second]")
        + block("three", more=", slot: third")
    )
    write_course(course, manifest("demo", blocks))
    _ = commit(course)
    _ = git(course, "update-ref", "refs/remotes/origin/main", "HEAD")
    return course


def rewrite(root: Path, blocks: str, head: str = "", name: str = "demo") -> None:
    write_course(root, manifest(name, blocks, head=head))


def errors_of(root: Path) -> list[str]:
    """Return the errors about names; the rewritten courses leave old folders behind."""
    return [e for e in course_check.check(root)[0] if "folder is not in course.yaml" not in e]


REST = block("two", more=", aliases: [second]") + block("three", more=", slot: third")


def gone(name: str) -> str:
    return (
        f"{name}: gone from course.yaml; add it to the `aliases` of the block that took its place, "
        "to `moved` of the course if another course has it now, "
        "or to `retired` of the course if its progress may be lost"
    )


def test_an_unchanged_course_passes(root: Path) -> None:
    assert errors_of(root) == []


def test_a_removed_block_fails(root: Path) -> None:
    rewrite(root, REST)
    assert errors_of(root) == [gone("one")]


def test_a_renamed_block_without_its_old_name_fails(root: Path) -> None:
    rewrite(root, block("first") + REST)
    assert errors_of(root) == [gone("one")]


def test_a_renamed_block_with_its_old_name_passes(root: Path) -> None:
    rewrite(root, block("first", more=", aliases: [one]") + REST)
    assert errors_of(root) == []


def test_a_dropped_old_name_fails(root: Path) -> None:
    rewrite(root, block("one") + block("two") + block("three", more=", slot: third"))
    assert errors_of(root) == [gone("second")]


def test_a_changed_slot_fails(root: Path) -> None:
    rewrite(
        root,
        block("one")
        + block("two", more=", aliases: [second]")
        + block("three", more=", slot: other"),
    )
    assert errors_of(root) == [gone("third")]


def test_a_new_slot_on_an_old_block_fails(root: Path) -> None:
    # The id still stands there, but progress would now be kept under `other` only.
    rewrite(root, block("one", more=", slot: other") + REST)
    assert errors_of(root) == [
        "one: progress is kept under this name; keep it as the `slot` of a block"
    ]


def test_variants_that_keep_the_old_name_as_their_slot_pass(root: Path) -> None:
    linux = block("one-linux", more=", slot: one, variant: linux")
    rewrite(root, linux + block("one-windows", more=", slot: one, variant: windows") + REST)
    assert errors_of(root) == []


def test_a_retired_name_passes(root: Path) -> None:
    rewrite(root, REST, head="retired: [one]\n")
    assert errors_of(root) == []


def test_a_retired_name_stays_retired(root: Path) -> None:
    rewrite(root, REST, head="retired: [one]\n")
    _ = commit(root)
    _ = git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    rewrite(root, REST)
    assert errors_of(root) == [gone("one")]


@pytest.mark.parametrize("more", ["", ", aliases: [old]", ", slot: old"])
def test_a_retired_name_is_never_used_again(root: Path, more: str) -> None:
    taken = "old" if more else "one"
    rewrite(root, block("one", more=more) + REST, head=f"retired: [{taken}]\n")
    assert f"course.yaml: retired name {taken} is used by a block" in errors_of(root)


@pytest.mark.parametrize(
    ("value", "error"),
    [
        ("[Old_One]", "course.yaml: retired: not a lower-case slug: 'Old_One'"),
        ("[7]", "course.yaml: retired: not a lower-case slug: 7"),
        ("one", "course.yaml: retired is not a list of names"),
    ],
)
def test_a_wrong_retired_entry_fails(root: Path, value: str, error: str) -> None:
    rewrite(root, block("one") + REST, head=f"retired: {value}\n")
    assert errors_of(root) == [error]


def test_a_renamed_course_names_its_old_name(root: Path) -> None:
    rewrite(root, block("one") + REST, name="demo-two")
    assert errors_of(root) == [
        "course.yaml: the course was named demo; add it to the `aliases` of the course"
    ]
    change(root, "course: demo-two\n", "course: demo-two\naliases: [demo]\n")
    assert errors_of(root) == []


def test_a_branch_that_is_behind_main_passes(root: Path) -> None:
    branch = git(root, "rev-parse", "HEAD")
    rewrite(root, block("one") + REST + block("four"))
    later = commit(root)
    _ = git(root, "update-ref", "refs/remotes/origin/main", later)
    _ = git(root, "reset", "--quiet", "--hard", branch)
    assert errors_of(root) == []


def test_without_anything_to_compare_with_it_passes(root: Path, tmp_path: Path) -> None:
    _ = git(root, "update-ref", "-d", "refs/remotes/origin/main")
    rewrite(root, REST)
    assert errors_of(root) == []
    plain = tmp_path / "plain"
    write_course(plain, manifest("demo", REST))
    assert errors_of(plain) == []


@pytest.mark.parametrize(
    "text", ["blocks: [", "- a list\n", "course: demo\n", "blocks: [{kind: lesson}]\n"]
)
def test_an_old_file_that_cannot_be_read_is_not_compared(root: Path, text: str) -> None:
    now = (root / "course.yaml").read_text(encoding="utf-8")
    _ = (root / "course.yaml").write_text(text, encoding="utf-8")
    _ = commit(root)
    _ = git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    _ = (root / "course.yaml").write_text(now, encoding="utf-8")
    assert errors_of(root) == []
