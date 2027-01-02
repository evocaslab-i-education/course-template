"""Roadmaps (`roadmap/1`): one file over several courses, its check, its lock and its pages."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course
import course_map
import course_roadmap
import course_site
import course_sources
from test_course_links import SHARED_HEAD, block, commit, git, manifest, write_course

QUIZ = """format: quiz/1
questions:
  - id: q
    prompt: {uk: 'Що?', en: 'What?'}
    choices:
      - {id: a, correct: true, text: {uk: A, en: A}, why: {uk: A, en: A}}
      - {id: b, correct: false, text: {uk: B, en: B}, why: {uk: B, en: B}}
"""
ROADMAP = """format: roadmap/1
roadmap: demo-road
version: 1
language: uk
languages: [uk, en]
title: {uk: Дорога, en: "A <road>"}
goal: {uk: Уміти все., en: Be able to do it.}
uses:
  base: {repo: acme/base-course, commit: BASE}
  web: {repo: acme/web-course, commit: WEB}
stages:
  - id: start
    title: {uk: Початок, en: Start}
    needs: [base:shell, base:editor]
    optional: [base:extra]
    project: {uk: Зроби раз., en: Make one thing.}
  - id: language
    title: {uk: Мова, en: Language}
    choice:
      - id: one
        title: {uk: Перша, en: One}
        needs: [web:one, web:shared]
      - id: two
        title: {uk: Друга, en: Two}
        needs: [web:two, web:shared]
    project: {uk: Зроби два., en: Make two.}
  - id: serve
    title: {uk: Сервіс, en: Service}
    needs: [web:serve]
    project: {uk: Зроби три., en: Make three.}
"""
BASE_BLOCKS = block("shell") + block("editor", "shell") + block("extra", "shell")
BASE_BLOCKS += block("more", "extra") + block("orphan") + block("lost", "orphan")
WEB_BLOCKS = block("one") + block("two") + block("shared") + block("serve", "shared")
WEB_BLOCKS += block("tail", "serve")


OPEN = "visibility: public\n"


def publish(remotes: Path, name: str, blocks: str, head: str = SHARED_HEAD) -> str:
    """Make a course repository in the folder that plays github.com; return its commit."""
    root = remotes / f"acme/{name}.git"
    write_course(root, manifest(name, blocks, head=head))
    return commit(root)


@pytest.fixture
def remotes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "remotes"
    monkeypatch.setenv("COURSE_GIT_BASE", f"file://{folder}")
    return folder


def roadmap_file(tmp_path: Path, remotes: Path, *, web: str = WEB_BLOCKS, base: str = BASE_BLOCKS) -> Path:
    """Write the roadmap over two published courses, locked; the web course names no licence."""
    pins = {"BASE": publish(remotes, "base-course", base), "WEB": publish(remotes, "web-course", web, OPEN)}
    text = ROADMAP
    for place, sha in pins.items():
        text = text.replace(place, sha)
    file = tmp_path / "road.yaml"
    _ = file.write_text(text, encoding="utf-8")
    course_roadmap.write_lock(file)
    return file


def change(file: Path, old: str, new: str) -> None:
    text = file.read_text(encoding="utf-8")
    assert old in text
    _ = file.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_a_roadmap_passes_offline_and_its_lock_holds_no_text(
    tmp_path: Path, remotes: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    file = roadmap_file(tmp_path, remotes)
    monkeypatch.setenv("COURSE_GIT_BASE", "file:///nowhere")
    monkeypatch.setenv("COURSE_CACHE", "/nowhere")
    assert course_roadmap.check(file) == []
    assert "Body of" not in (tmp_path / "road.lock.json").read_text(encoding="utf-8")
    assert course.main(["roadmap", "check", str(file)]) == 0
    assert capsys.readouterr().out == "course roadmap check: 0 errors\n"


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("needs: [web:serve]", "needs: [web:ghost]", "stage serve: unknown block web:ghost"),
        ("needs: [web:serve]", "needs: [other:serve]", "stage serve: unknown block other:serve"),
        ("optional: [base:extra]", "optional: [base:ghost]", "stage start: unknown block base:ghost"),
        # Wrong order, in each way a block can come too late or not on every way.
        (
            "[base:shell, base:editor]",
            "[base:editor, base:shell]",
            "stage start: base-course:editor needs base-course:shell, which comes after it",
        ),
        (
            "[base:shell, base:editor]",
            "[base:editor]",
            "stage start: base-course:editor needs base-course:shell, which no stage has",
        ),
        (
            "needs: [base:shell, base:editor]\n    optional: [base:extra]",
            "needs: [base:editor]\n    optional: [base:shell]",
            "stage start: base-course:editor needs base-course:shell, which is only optional",
        ),
        (
            "needs: [web:two, web:shared]",
            "needs: [web:two]",
            "stage serve: web-course:serve needs web-course:shared, which not every choice has",
        ),
        (
            "needs: [web:serve]",
            "needs: [web:serve, base:shell]",
            "stage serve: base-course:shell is listed twice",
        ),
        # An optional block is not there for later ones, and is listed once.
        (
            "needs: [web:serve]",
            "needs: [web:serve, base:extra]",
            "stage serve: base-course:extra is listed twice",
        ),
        (
            "needs: [web:serve]\n",
            "needs: [web:serve]\n    optional: [base:extra]\n",
            "stage serve: base-course:extra is listed twice",
        ),
        (
            "optional: [base:extra]",
            "optional: [base:extra, base:more]",
            "stage start: base-course:more needs base-course:extra, which is only optional",
        ),
        # A way of a choice and an optional block are held to the same order.
        (
            "needs: [web:one, web:shared]",
            "needs: [web:shared, web:tail]",
            "stage language: web-course:tail needs web-course:serve, which comes later, in stage serve",
        ),
        (
            "needs: [web:two, web:shared]",
            "needs: [web:shared, base:lost]",
            "stage language: base-course:lost needs base-course:orphan, which no stage has",
        ),
        (
            "optional: [base:extra]",
            "optional: [web:tail]",
            "stage start: web-course:tail needs web-course:serve, which comes later, in stage serve",
        ),
        (
            "optional: [base:extra]",
            "optional: [base:lost]",
            "stage start: base-course:lost needs base-course:orphan, which no stage has",
        ),
        ("version: 1", "version: 2", "version 2 has no entry in `changes`"),
        ("format: roadmap/1", "format: roadmap/2", "expected `format: roadmap/1`"),
        ("goal: {uk: Уміти все., en: Be able to do it.}", "goal: {uk: Уміти все.}", "goal: no text.en"),
        ("    project: {uk: Зроби три., en: Make three.}\n", "", "stage serve: project: no text.uk"),
        ("id: serve", "id: start", "stage start: duplicate id"),
        ("needs: [web:serve]", "need: [web:serve]", "stage serve: unknown key need"),
        ("roadmap: demo-road", "roadmap: Demo Road", "not a lower-case slug"),
        ("base: {repo: acme/base-course", "base: {repo: nowhere", "repo is not <owner>/<name>"),
    ],
)
def test_the_check_refuses(tmp_path: Path, remotes: Path, old: str, new: str, expected: str) -> None:
    file = roadmap_file(tmp_path, remotes)
    change(file, old, new)
    assert any(expected in error for error in course_roadmap.check(file)), course_roadmap.check(file)


def test_a_stage_that_needs_a_block_of_a_later_one_is_refused(tmp_path: Path, remotes: Path) -> None:
    file = roadmap_file(tmp_path, remotes)
    change(file, "needs: [base:shell, base:editor]", "needs: [base:shell, base:editor, web:serve]")
    change(file, "    needs: [web:serve]\n", "    needs: [web:serve, web:shared]\n")
    assert (
        "stage start: web-course:serve needs web-course:shared, which comes later, in stage language"
        in course_roadmap.check(file)
    )


def test_a_loop_is_refused(tmp_path: Path, remotes: Path) -> None:
    looped = block("one") + block("two") + block("shared", "serve") + block("serve", "shared")
    file = roadmap_file(tmp_path, remotes, web=looped)
    assert any(error.startswith("cyclic requires: ") for error in course_roadmap.check(file))


def test_the_pages_link_to_blocks_trees_and_quizzes(tmp_path: Path, remotes: Path) -> None:
    root = remotes / "acme/web-course.git"
    base = publish(remotes, "base-course", BASE_BLOCKS)
    write_course(root, manifest("web-course", WEB_BLOCKS, head=OPEN + "title: {uk: Веб, en: The web}\n"))
    _ = (root / "blocks" / "serve" / "quiz.yaml").write_text(QUIZ, encoding="utf-8")
    _ = (root / "blocks" / "serve" / "page.html").write_text("<script></script>", encoding="utf-8")
    examples = ("Dockerfile", "Dockerfile.dockerignore", "schema.sql")
    for name in examples:
        _ = (root / "blocks" / "serve" / name).write_text("x\n", encoding="utf-8")
    text = ROADMAP.replace("BASE", base).replace("WEB", commit(root))
    file = tmp_path / "road.yaml"
    _ = file.write_text(text, encoding="utf-8")
    course_roadmap.write_lock(file)
    out = tmp_path / "out"

    assert course.main(["roadmap", "site", str(file), "--out", str(out)]) == 0

    page = (out / "index.en.html").read_text(encoding="utf-8")
    assert "A &lt;road&gt;" in page
    assert "<road>" not in page
    assert "Be able to do it." in page
    assert "Make three." in page
    # A course is called by its title.
    assert "<small>The web · " in page
    for name in ("web-course", "base-course"):
        assert (out / "courses" / name / "tree.en.html").is_file()
    links = ["blocks/serve/en.html", "tree.en.html#block-serve", "blocks/serve/en.html#quiz"]
    assert all(f'href="courses/web-course/{link}"' in page for link in links)
    assert 'href="courses/base-course/blocks/shell/en.html"' in page
    # No quiz, no link to one.
    assert "blocks/shell/en.html#quiz" not in page
    assert page.index('id="stage-start"') < page.index('id="stage-serve"')
    assert (out / "index.html").is_file()
    assert (out / "index.uk.html").is_file()
    assert (out / "ui" / "ui.css").is_file()
    # A page of a course that could run a script on our host is not copied.
    assert not (out / "courses" / "web-course" / "blocks" / "serve" / "page.html").exists()
    # The example files that a lesson needs are.
    assert all((out / "courses/web-course/blocks/serve" / name).is_file() for name in examples)
    # A second build replaces the first one.
    assert course.main(["roadmap", "site", str(file), "--out", str(out)]) == 0


@pytest.mark.parametrize("head", ["", "visibility: private\n", "visibility: Public\n"])
def test_a_course_not_declared_public_is_named_and_not_built(
    tmp_path: Path, remotes: Path, head: str, capsys: pytest.CaptureFixture[str]
) -> None:
    pins = {
        "BASE": publish(remotes, "base-course", BASE_BLOCKS),
        "WEB": publish(remotes, "web-course", WEB_BLOCKS, head),
    }
    text = ROADMAP
    for place, sha in pins.items():
        text = text.replace(place, sha)
    file = tmp_path / "road.yaml"
    _ = file.write_text(text, encoding="utf-8")
    course_roadmap.write_lock(file)
    out = tmp_path / "out"

    assert course.main(["roadmap", "site", str(file), "--out", str(out)]) == 0

    told = capsys.readouterr()
    assert told.out == f"roadmap: 1 courses in {out}\n"
    assert "warning: web-course is not declared public: only named" in told.err
    assert (out / "courses" / "base-course" / "tree.en.html").is_file()
    assert not (out / "courses" / "web-course").exists()
    files = [one for one in out.rglob("*") if one.is_file()]
    assert not any(b"Body of serve" in one.read_bytes() for one in files)
    for lang, soon in (("en", "not public yet"), ("uk", "ще не публічний")):
        page = (out / f"index.{lang}.html").read_text(encoding="utf-8")
        assert f"<a>serve {lang.upper()}</a> <small>({soon})</small>" in page
        assert "courses/web-course" not in page
        assert "acme/web-course" not in page


def test_a_lock_that_calls_a_private_course_public_builds_nothing(tmp_path: Path, remotes: Path) -> None:
    pins = {
        "BASE": publish(remotes, "base-course", BASE_BLOCKS),
        "WEB": publish(remotes, "web-course", WEB_BLOCKS, ""),
    }
    text = ROADMAP
    for place, sha in pins.items():
        text = text.replace(place, sha)
    file = tmp_path / "road.yaml"
    _ = file.write_text(text, encoding="utf-8")
    course_roadmap.write_lock(file)
    call_public(tmp_path / "road.lock.json", "web-course")
    with pytest.raises(SystemExit, match="acme/web-course: the lock says public"):
        _ = course_roadmap.build(file, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def call_public(lock: Path, name: str) -> None:
    """Edit a lock so that it calls a course public, with a right digest."""
    held = json.loads(lock.read_text(encoding="utf-8"))
    for source in held["sources"].values():
        if source["course"] == name:
            source["visibility"] = "public"
    held["digest"] = course_map.lock_digest(held["sources"])
    _ = lock.write_text(json.dumps(held), encoding="utf-8")


def test_a_broken_roadmap_is_not_built(tmp_path: Path, remotes: Path) -> None:
    file = roadmap_file(tmp_path, remotes)
    change(file, "needs: [web:serve]", "needs: [web:ghost]")
    with pytest.raises(SystemExit, match="unknown block web:ghost"):
        _ = course_roadmap.build(file, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_roadmap_site_refuses_non_empty_foreign_folder(tmp_path: Path, remotes: Path) -> None:
    file = roadmap_file(tmp_path, remotes)
    out = tmp_path / "foreign"
    out.mkdir()
    keep = out / "keep.txt"
    _ = keep.write_text("mine\n", encoding="utf-8")

    with pytest.raises(SystemExit, match="not an earlier site build"):
        _ = course_roadmap.build(file, out)
    assert keep.read_text(encoding="utf-8") == "mine\n"


def test_a_lock_that_differs_from_the_pins_is_found(
    tmp_path: Path, remotes: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = roadmap_file(tmp_path, remotes)
    assert course.main(["roadmap", "lock", str(file), "--check"]) == 0
    lock = tmp_path / "road.lock.json"
    held = json.loads(lock.read_text(encoding="utf-8"))
    held["sources"] = {}
    _ = lock.write_text(json.dumps(held), encoding="utf-8")
    assert any("edited by hand" in error for error in course_roadmap.check(file))
    assert course.main(["roadmap", "lock", str(file), "--check"]) == 1
    assert "differs" in capsys.readouterr().err


HOSTILE = '"><script>alert(1)</script>'


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("language: uk\n", f"language: uk\nsite: 'https://example.org/{HOSTILE}'\n", "site is not"),
        ("language: uk\n", f"language: '{HOSTILE}'\n", "`language` is not one of its `languages`"),
    ],
)
def test_a_hostile_course_is_not_built(
    tmp_path: Path, remotes: Path, old: str, new: str, expected: str
) -> None:
    root = remotes / "acme/web-course.git"
    write_course(root, manifest("web-course", WEB_BLOCKS, head=OPEN).replace(old, new))
    base = publish(remotes, "base-course", BASE_BLOCKS)
    file = tmp_path / "road.yaml"
    _ = file.write_text(ROADMAP.replace("BASE", base).replace("WEB", commit(root)), encoding="utf-8")
    course_roadmap.write_lock(file)

    with pytest.raises(SystemExit, match=expected):
        _ = course_roadmap.build(file, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_the_site_of_a_course_escapes_its_address(tmp_path: Path) -> None:
    root = tmp_path / "hostile"
    write_course(root, manifest("hostile", block("one"), head=f"site: '{HOSTILE}'\n"))
    _ = course_site.build_site(root, tmp_path / "out")
    for page in (tmp_path / "out").rglob("*.html"):
        assert "<script>alert" not in page.read_text(encoding="utf-8"), page


def test_a_pinned_course_with_a_bad_name_is_not_built_though_its_lock_looks_right(
    tmp_path: Path, remotes: Path
) -> None:
    file = roadmap_file(tmp_path, remotes)
    root = remotes / "acme/web-course.git"
    good = course_map.load(root)
    old = git(root, "rev-parse", "HEAD")
    manifest_file = root / "course.yaml"
    text = manifest_file.read_text(encoding="utf-8")
    _ = manifest_file.write_text(
        text.replace("course: web-course", 'course: "../../escaped"'), encoding="utf-8"
    )
    bad = commit(root)
    change(file, old, bad)
    # Written by hand: the lock keeps the good name, so only the course at the pin is wrong.
    lock_path = tmp_path / "road.lock.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    entry = lock["sources"].pop(f"acme/web-course@{old}")
    assert entry["course"] == good["course"]
    lock["sources"][f"acme/web-course@{bad}"] = entry
    lock["digest"] = course_map.lock_digest(lock["sources"])
    _ = lock_path.write_text(json.dumps(lock), encoding="utf-8")
    assert course_roadmap.check(file) == []

    with pytest.raises(SystemExit, match="not a lower-case slug"):
        _ = course_roadmap.build(file, tmp_path / "out")
    assert not (tmp_path / "out").exists()
    assert not list(tmp_path.rglob("escaped*"))


def using(remotes: Path, name: str, blocks: str, repo: str, pin: str, path: str) -> str:
    """Publish a course that shows a block of another one, with its lock; return its commit."""
    root = remotes / f"acme/{name}.git"
    head = f"{SHARED_HEAD}uses:\n  other: {{repo: {repo}, commit: {pin}}}\n"
    paths = f"\n  - {{id: all, title: {{uk: A, en: A}}, blocks: [other:{path}]}}"
    write_course(root, manifest(name, blocks, paths, head))
    lock = course_sources.lock_text(course_map.load(root))
    _ = (root / "course.lock.json").write_text(lock, encoding="utf-8")
    return commit(root)


def test_the_lock_of_a_course_cannot_publish_a_repository_that_the_roadmap_does_not_name(
    tmp_path: Path, remotes: Path
) -> None:
    other = publish(remotes, "other-course", block("private"))
    web = using(remotes, "web-course", WEB_BLOCKS, "acme/other-course", other, "private")
    base = publish(remotes, "base-course", BASE_BLOCKS)
    file = tmp_path / "road.yaml"
    _ = file.write_text(ROADMAP.replace("BASE", base).replace("WEB", web), encoding="utf-8")
    course_roadmap.write_lock(file)

    with pytest.raises(SystemExit, match="acme/other-course, which the roadmap does not name"):
        _ = course_roadmap.build(file, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_a_course_may_show_an_older_commit_of_a_course_that_the_roadmap_names(
    tmp_path: Path, remotes: Path
) -> None:
    older = publish(remotes, "base-course", BASE_BLOCKS)
    web = using(remotes, "web-course", WEB_BLOCKS, "acme/base-course", older, "shell")
    base = publish(remotes, "base-course", BASE_BLOCKS + block("newer"))
    file = tmp_path / "road.yaml"
    _ = file.write_text(ROADMAP.replace("BASE", base).replace("WEB", web), encoding="utf-8")
    course_roadmap.write_lock(file)

    _ = course_roadmap.build(file, tmp_path / "out")
    shared = tmp_path / "out" / "courses" / "web-course" / "shared"
    assert (shared / f"base-course-{older[:12]}" / "shell" / "en.html").is_file()
