"""`tree.json` as the contract for hosts: the sample file, the commit, the same bytes."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "template" / "tools"))

import course_site
import course_tree
from conftest import stand_in
from test_course_links import block, commit, manifest, write_course

SAMPLE = Path(__file__).parent / "vectors" / "tree.json"
# The sample's commit: a real one changes with the helpers that write the course.
SAMPLE_COMMIT = "0123456789abcdef0123456789abcdef01234567"
CHANGE = "{version: 2, date: 2026-12-25, kind: added, text: {uk: 'Додано приклад.', en: 'An example.'}}"
WHEN = "{uk: 'Коли треба швидше.', en: 'You need it faster.'}"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """Two core blocks, one renamed with a second version, and an optional one; one path."""
    blocks = (
        block("one")
        + block("two", "one", f", version: 2, aliases: [second], changes: [{CHANGE}]")
        + block("extra", "one", f", importance: optional, needed_by: [{{block: two, when: {WHEN}}}]")
    )
    paths = "\n  - {id: standard, title: {uk: Стандартний, en: Standard}, blocks: [one, two]}"
    skills = "skills:\n  one: {uk: Перше, en: First}\nauthors: Ada Lovelace\n"
    write_course(tmp_path / "demo", manifest("demo", blocks, paths, skills))
    _ = (tmp_path / "demo" / ".gitignore").write_text("build/\n", encoding="utf-8")
    return tmp_path / "demo"


def tree_of(root: Path) -> str:
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    return (out / "tree.json").read_text(encoding="utf-8")


def test_the_sample_is_what_the_tool_writes(root: Path) -> None:
    head = commit(root)
    written = tree_of(root).replace(head, SAMPLE_COMMIT).replace(head[:12], SAMPLE_COMMIT[:12])
    assert written == SAMPLE.read_text(encoding="utf-8")


def test_a_reader_of_the_old_keys_still_finds_them(root: Path) -> None:
    tree = json.loads(tree_of(root))
    assert tree["format"] == "course-tree/1"
    old = "id progress was course title kind level status step requires importance needed_by provides url"
    for node in tree["nodes"]:
        assert set(old.split()) <= set(node)


def test_the_commit_is_named_only_when_it_holds_the_content(root: Path) -> None:
    assert json.loads(tree_of(root))["commit"] is None
    head = commit(root)
    assert json.loads(tree_of(root))["commit"] == head
    _ = (root / "blocks" / "one" / "new.txt").write_text("not committed\n", encoding="utf-8")
    assert json.loads(tree_of(root))["commit"] is None


def test_an_untracked_file_counts_although_git_is_set_to_hide_it(root: Path) -> None:
    _ = commit(root)
    _ = subprocess.run(["git", "-C", str(root), "config", "status.showUntrackedFiles", "no"], check=True)
    _ = (root / "blocks" / "one" / "new.txt").write_text("not committed\n", encoding="utf-8")
    assert json.loads(tree_of(root))["commit"] is None


def test_a_folder_inside_another_repository_has_no_commit(root: Path, tmp_path: Path) -> None:
    _ = commit(tmp_path)
    assert json.loads(tree_of(root))["commit"] is None


def test_the_bytes_are_the_same_for_one_commit(root: Path, tmp_path: Path) -> None:
    _ = commit(root)
    built: list[bytes] = []
    for seed in ("1", "2"):
        out = tmp_path / f"site{seed}"
        _ = subprocess.run(
            [sys.executable, str(ROOT / "template/tools/course.py"), "--root", str(root), "site", "--out", str(out)],
            check=True,
            capture_output=True,
            # Another process has no test double for the download of Atlas.
            env={**os.environ, "PYTHONHASHSEED": seed, "COURSE_ATLAS": stand_in(tmp_path)},
        )
        built.append((out / "tree.json").read_bytes())
    assert built[0] == built[1]


def test_the_tool_version_is_the_one_of_the_package() -> None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.findall(r'^version = "(.*)"$', text, re.MULTILINE) == [course_tree.TOOL_VERSION]


def test_tree_json_names_who_wrote_it_and_which_release() -> None:
    commit = "a" * 40
    named = course_tree.release({"authors": " Ada\n Lovelace ", "version": "1.4.0"}, commit)
    assert named == {"author": "Ada Lovelace", "version": "1.4.0"}
    assert course_tree.release({}, commit) == {"version": "a" * 12}
    assert course_tree.release({}, None) == {}
