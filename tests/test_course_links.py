"""Links between courses: `uses` at a pin, `course.lock.json`, the shared pages of the site and `see`."""

import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course
import course_check
import course_map
import course_site
import course_sources

GIT = "acme/git-course"
BLOCK = (
    "  - {{id: {id}, kind: lesson, level: 1, requires: [{requires}], provides: [{id}], tags: [],"
    " status: draft, title: {{uk: '{id} UK', en: '{id} EN'}}{more}}}\n"
)


def manifest(name: str, blocks: str, paths: str = "", head: str = "") -> str:
    """Return a course.yaml."""
    return (
        f"format: course/1\ncourse: {name}\nlanguage: uk\nlanguages: [uk, en]\n{head}"
        f"blocks:\n{blocks}paths:{paths or ' []'}\n"
    )


def block(name: str, requires: str = "", more: str = "") -> str:
    return BLOCK.format(id=name, requires=requires, more=more)


def write_course(root: Path, text: str) -> None:
    """Write course.yaml and a folder with a text per language for each block (the box comes from `pin`)."""
    root.mkdir(parents=True, exist_ok=True)
    _ = (root / "course.yaml").write_text(text, encoding="utf-8")
    loaded = course_map.load(root)
    for item in loaded["blocks"]:
        folder = root / "blocks" / item["id"]
        folder.mkdir(parents=True, exist_ok=True)
        for lang in loaded["languages"]:
            box = " ".join(course_map.words("block", lang).values())
            if any(":" not in r for r in item["requires"]):
                box = course_map.need_box(loaded, item, lang).removeprefix("> ")
            _ = (folder / f"{lang}.md").write_text(
                f"# {item['id']}\n\n> {box}\n\nBody of {item['id']}.\n", encoding="utf-8"
            )


def git(root: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "-C", str(root), *arguments],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def commit(root: Path) -> str:
    """Commit everything and return the full commit id."""
    if not (root / ".git").exists():
        _ = git(root, "init", "--quiet")
    _ = git(root, "add", "-A")
    _ = git(root, "commit", "--quiet", "--no-gpg-sign", "-m", "x")
    return git(root, "rev-parse", "HEAD")


SHARED_HEAD = "licence: CC-BY-SA-4.0\nauthors: Acme <authors>\n"


@pytest.fixture
def remotes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder that plays github.com, and an empty cache."""
    folder = tmp_path / "remotes"
    folder.mkdir()
    monkeypatch.setenv("COURSE_GIT_BASE", f"file://{folder}")
    monkeypatch.setenv("COURSE_CACHE", str(tmp_path / "cache"))
    return folder


@pytest.fixture
def pinned(remotes: Path) -> str:
    """The shared course: what-is-git <- first-commit."""
    root = remotes / f"{GIT}.git"
    write_course(
        root,
        manifest(
            "git-course", block("what-is-git") + block("first-commit", "what-is-git"), head=SHARED_HEAD
        ),
    )
    _ = (root / "blocks" / "first-commit" / "demo.txt").write_text("demo\n", encoding="utf-8")
    return commit(root)


def consumer(root: Path, sha: str, *, head: str = "", path: str = "git:first-commit, own") -> Path:
    uses = f"{SHARED_HEAD}uses:\n  git: {{repo: {GIT}, commit: {sha}}}\n"
    paths = f"\n  - {{id: standard, title: {{uk: S, en: S}}, blocks: [{path}]}}"
    write_course(root, manifest("demo", block("own", "git:first-commit"), paths, uses + head))
    return root


@pytest.fixture
def demo(tmp_path: Path, pinned: str) -> Path:
    """A course whose block and path use the shared one, locked."""
    root = consumer(tmp_path / "demo", pinned)
    course_sources.write_lock(root)
    return root


def errors_of(root: Path) -> list[str]:
    return course_check.check(root)[0]


def change(root: Path, old: str, new: str) -> None:
    file = root / "course.yaml"
    text = file.read_text(encoding="utf-8")
    assert old in text
    _ = file.write_text(text.replace(old, new), encoding="utf-8")


def test_a_pinned_block_passes_offline(
    demo: Path, pinned: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COURSE_GIT_BASE", "file:///nowhere")
    monkeypatch.setenv("COURSE_CACHE", "/nowhere")
    assert errors_of(demo) == []
    box = (demo / "blocks" / "own" / "en.md").read_text(encoding="utf-8").split("\n")[2]
    url = f"https://github.com/{GIT}/blob/{pinned}/blocks/first-commit/en.md"
    assert box == f"> **You need first:** [first-commit EN]({url})."


def test_an_unknown_shared_block_fails(demo: Path) -> None:
    change(demo, "git:first-commit", "git:ghost")
    errors = errors_of(demo)
    assert "own: requires: unknown block git:ghost" in errors
    assert "path standard: unknown block git:ghost" in errors


def test_a_broken_time_of_a_shared_block_fails(tmp_path: Path, remotes: Path) -> None:
    root = remotes / f"{GIT}.git"
    timed = block("first-commit", more=", minutes: '5'")
    write_course(root, manifest("git-course", timed, head=SHARED_HEAD))
    demo = consumer(tmp_path / "demo", commit(root))
    course_sources.write_lock(demo)
    assert "git-course:first-commit: minutes is not a whole number above 0: '5'" in errors_of(demo)


def test_an_unknown_alias_fails(demo: Path) -> None:
    change(demo, "requires: [git:first-commit]", "requires: [other:first-commit]")
    assert "own: requires: unknown block other:first-commit" in errors_of(demo)


@pytest.mark.parametrize("pin", ["", ", commit: main", ", commit: abc1234"])
def test_a_missing_or_floating_pin_fails(demo: Path, pinned: str, pin: str) -> None:
    change(demo, f", commit: {pinned}", pin)
    assert any("uses git: no pinned commit" in error for error in errors_of(demo))


def test_a_pin_without_its_lock_fails(demo: Path, pinned: str) -> None:
    change(demo, pinned, "a" * 40)
    assert any("uses git: course.lock.json has no" in error for error in errors_of(demo))
    (demo / "course.lock.json").unlink()
    assert any("uses git: course.lock.json has no" in error for error in errors_of(demo))


def test_a_lock_entry_that_nothing_uses_fails(demo: Path) -> None:
    file = demo / "course.lock.json"
    lock = json.loads(file.read_text(encoding="utf-8"))
    (entry,) = lock["sources"].values()
    lock["sources"][f"{GIT}@{'1' * 40}"] = entry
    lock["digest"] = course_map.lock_digest(lock["sources"])
    _ = file.write_text(json.dumps(lock), encoding="utf-8")
    assert any("which nothing uses" in error for error in errors_of(demo))


def test_a_cycle_across_repos_fails(tmp_path: Path, remotes: Path) -> None:
    old = remotes / "acme/demo.git"
    write_course(old, manifest("demo", block("own"), head=SHARED_HEAD))
    old_sha = commit(old)
    shared = remotes / f"{GIT}.git"
    uses = f"uses:\n  demo: {{repo: acme/demo, commit: {old_sha}}}\n"
    write_course(
        shared, manifest("git-course", block("first-commit", "demo:own"), head=SHARED_HEAD + uses)
    )
    root = consumer(tmp_path / "demo", commit(shared))
    course_sources.write_lock(root)
    assert "cyclic requires: own -> git-course:first-commit -> own" in errors_of(root)


def test_two_versions_of_a_block_in_one_path_fail(tmp_path: Path, remotes: Path, pinned: str) -> None:
    shared = remotes / f"{GIT}.git"
    _ = (shared / "note.txt").write_text("x\n", encoding="utf-8")
    newer = commit(shared)
    root = consumer(tmp_path / "demo", pinned, path="git:first-commit, own")
    change(root, "uses:\n", f"uses:\n  git2: {{repo: {GIT}, commit: {newer}}}\n")
    change(root, "own]", "own, git2:what-is-git]")
    course_sources.write_lock(root)
    # what-is-git comes in twice: named through git2, and required by git:first-commit
    expected = f"path standard: git-course:what-is-git at two commits: {', '.join(sorted([pinned[:12], newer[:12]]))}"
    assert expected in errors_of(root)


def test_a_public_course_needs_public_sources(demo: Path) -> None:
    change(demo, "language: uk\n", "language: uk\nvisibility: public\n")
    assert f"uses git: a public course uses {GIT}, which is not marked public" in errors_of(demo)


def test_a_source_must_name_its_licence_and_authors(tmp_path: Path, remotes: Path) -> None:
    shared = remotes / f"{GIT}.git"
    write_course(shared, manifest("git-course", block("first-commit")))
    root = consumer(tmp_path / "demo", commit(shared))
    with pytest.raises(SystemExit, match="licence"):
        course_sources.write_lock(root)
    assert not (root / "course.lock.json").exists()


SEE = "see: [{{ref: '{type}:P-1', title: {{uk: Про, en: About}}{more}}}]"
URL = ", url: 'https://example.org/p'"


@pytest.mark.parametrize(
    ("kind", "more", "public", "expected"),
    [
        ("practice", "", False, None),
        ("explainer", URL + ", visibility: public", True, None),
        ("blog", "", False, "own: see: blog:P-1 is not one of: explainer, practice, skill"),
        ("skill", URL, True, "own: see: a public course links the private skill:P-1"),
        ("skill", ", visibility: public", True, "own: see: public skill:P-1 has no url"),
        ("skill", ", url: 'http://x.org'", False, "own: see: skill:P-1: the url is not https"),
        ("skill", ", visibility: secret", False, "own: see: skill:P-1: unknown visibility secret"),
    ],
)
def test_see_links(tmp_path: Path, kind: str, more: str, public: bool, expected: str | None) -> None:
    text = manifest("demo", block("own", more=", " + SEE.format(type=kind, more=more)))
    if public:
        keys = "visibility: public\nrepository: o/demo\nsite: https://example.org/\nlicence: CC-BY-4.0\n"
        keys += "title: {uk: Демо, en: Demo}\ndescription: {uk: Про, en: About}\n"
        text = text.replace("language: uk\n", f"language: uk\n{keys}")
    write_course(tmp_path / "demo", text)
    assert errors_of(tmp_path / "demo") == ([expected] if expected else [])


def test_a_public_link_that_leads_to_a_sign_in_page_is_dead(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    more = ", " + SEE.format(type="skill", more=URL + ", visibility: public")
    write_course(tmp_path / "demo", manifest("demo", block("own", more=more)))
    loaded = course_map.load(tmp_path / "demo")
    for final, count in (("https://example.org/p/", 0), ("https://login.example.net/", 1)):
        answer = MagicMock()
        answer.__enter__.return_value.url = final
        monkeypatch.setattr("urllib.request.urlopen", MagicMock(return_value=answer))
        assert len(course_sources.dead_links(loaded)) == count


def test_the_site_renders_the_shared_text_with_its_source(demo: Path, pinned: str) -> None:
    change(demo, "title: {uk: 'own UK'", "see: [{ref: 'skill:s', title: {en: A <skill>, uk: Н}}], title: {uk: 'own UK'")
    out = demo / "build" / "site"
    assert course_site.build_site(demo, out) == 10  # 2 indexes, 2 trees, own and two shared blocks in 2 languages
    shared = f"shared/git-course-{pinned[:12]}"
    page = (out / shared / "first-commit" / "en.html").read_text(encoding="utf-8")
    assert "Body of first-commit." in page
    assert "Acme &lt;authors&gt;" in page
    assert "https://creativecommons.org/licenses/by-sa/4.0/" in page
    assert f"https://github.com/{GIT}/blob/{pinned}/blocks/first-commit/en.md" in page
    assert f'href="../../../{shared}/what-is-git/en.html"' in page
    assert 'href="../../../index.en.html"' in page
    assert (out / shared / "first-commit" / "demo.txt").is_file()
    assert f'href="{shared}/first-commit/en.html"' in (out / "index.en.html").read_text(encoding="utf-8")
    own = (out / "blocks" / "own" / "en.html").read_text(encoding="utf-8")
    assert f'href="../../{shared}/first-commit/en.html"' in own
    assert "A &lt;skill&gt;" in own


def test_the_site_links_out_when_the_source_is_unreachable(
    demo: Path, pinned: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("COURSE_GIT_BASE", "file:///nowhere")
    monkeypatch.setenv("COURSE_CACHE", str(tmp_path / "empty"))
    out = demo / "build" / "site"
    assert course_site.build_site(demo, out) == 6
    assert "warning: no access to acme/git-course" in capsys.readouterr().err
    url = f"https://github.com/{GIT}/blob/{pinned}/blocks/first-commit/en.md"
    assert f'href="{url}"' in (out / "index.en.html").read_text(encoding="utf-8")
    with pytest.raises(SystemExit):
        _ = course_site.build_site(demo, out, strict=True)


def test_pin_moves_the_manifest_the_boxes_and_the_lock(demo: Path, pinned: str, remotes: Path) -> None:
    shared = remotes / f"{GIT}.git"
    change(shared, "first-commit EN", "First commit, new title")
    newer = commit(shared)
    course_sources.pin(demo, "git", newer)
    assert errors_of(demo) == []
    box = (demo / "blocks" / "own" / "en.md").read_text(encoding="utf-8")
    assert "First commit, new title" in box
    for file in [demo / "course.yaml", demo / "course.lock.json", demo / "blocks" / "own" / "uk.md"]:
        assert pinned not in file.read_text(encoding="utf-8")


def test_a_failed_pin_changes_nothing(demo: Path) -> None:
    before = {file: file.read_bytes() for file in demo.rglob("*") if file.is_file()}
    with pytest.raises(SystemExit, match="cannot read"):
        course_sources.pin(demo, "git", "2" * 40)
    assert before == {file: file.read_bytes() for file in demo.rglob("*") if file.is_file()}


def test_a_hand_edited_lock_is_found(demo: Path) -> None:
    assert course.lock_is_current(demo)
    file = demo / "course.lock.json"
    _ = file.write_text(file.read_text(encoding="utf-8").replace("first-commit EN", "Other"), encoding="utf-8")
    assert not course.lock_is_current(demo)


def ref(name: str, **parts: str) -> course_map.Ref:
    """Return the expected parts; the others are empty and the kind is block."""
    empty = dict.fromkeys(course_map.Ref._fields, "")
    return course_map.Ref(**{**empty, "kind": "block", "id": name, **parts})


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("own", ref("own")),
        ("block:own", ref("own")),
        ("git:first", ref("first", alias="git")),
        ("block:git-course/first", ref("first", course="git-course")),
        ("block:acme/git-course/first", ref("first", publisher="acme", course="git-course")),
        ("block:git-course/first@2", ref("first", course="git-course", version="2")),
        ("git:first@1.4.0", ref("first", alias="git", version="1.4.0")),
        ("block:own?lang=en", ref("own", lang="en")),
        ("block:own?variant=windows&lang=uk", ref("own", lang="uk", variant="windows")),
        ("block:own#перший-крок", ref("own", anchor="перший-крок")),
        (
            "block:acme/c/b@2?lang=en&variant=linux#a",
            ref(
                "b",
                publisher="acme",
                course="c",
                version="2",
                lang="en",
                variant="linux",
                anchor="a",
            ),
        ),
        ("practice:P-k7m3q#a", ref("P-k7m3q", kind="practice", anchor="a")),
        ("explainer:acme/web/x", ref("x", kind="explainer", publisher="acme", course="web")),
        ("skill:x@3", ref("x", kind="skill", version="3")),
    ],
)
def test_a_reference_with_each_optional_part(text: str, expected: course_map.Ref) -> None:
    assert course_map.parse_ref(text) == expected


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", "the id"),
        ("block:", "the id"),
        ("block:git-course/", "the id"),
        ("own block", "the id"),
        ("own\n", "the id"),
        ("git:a:b", "the id"),
        ("block:/own", "before the id"),
        ("block:a/b/c/d", "before the id"),
        ("block:../x", "before the id"),
        ("block:github.com/acme/x", "before the id"),
        ("git-course/first", "no kind"),
        (":own", "unknown kind"),
        ("blog:acme/x", "unknown kind"),
        ("https://example.org/x", "unknown kind"),
        ("Git:x", "unknown kind"),
        ("own@", "the version"),
        ("own@main", "the version"),
        ("own@0", "the version"),
        ("own@1.2", "the version"),
        ("own@" + "c" * 40, "the version"),
        ("own?", "after \\?"),
        ("own?lang", "after \\?"),
        ("own?branch=main", "after \\?"),
        ("own?lang=en&lang=uk", "after \\?"),
        ("own#", "the anchor"),
        ("own#a b", "the anchor"),
        ("own#a#b", "the anchor"),
    ],
)
def test_a_bad_reference_is_refused(text: str, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        _ = course_map.parse_ref(text)


def versioned(tmp_path: Path, remotes: Path) -> tuple[Path, str]:
    """A locked course whose source names a publisher, a release, a block version and old names."""
    source = remotes / f"{GIT}.git"
    head = f"{SHARED_HEAD}publisher: acme\nversion: 1.4.0\naliases: [old-course]\n"
    more = ", version: 2, aliases: [old-commit]"
    write_course(source, manifest("git-course", block("first-commit", more=more), head=head))
    sha = commit(source)
    root = consumer(tmp_path / "demo", sha, head="publisher: acme\n")
    course_sources.write_lock(root)
    return root, sha


def test_every_written_form_names_the_same_block(tmp_path: Path, remotes: Path) -> None:
    root, sha = versioned(tmp_path, remotes)
    courses = course_map.load_all(root)
    for text in (
        "git:first-commit",
        "git:first-commit@2",
        "git:first-commit@1.4.0",
        "block:git-course/first-commit",
        "block:acme/git-course/first-commit@2",
        # A renamed block or course keeps its old name.
        "git:old-commit",
        "block:old-course/old-commit",
    ):
        assert course_map.resolve(courses, "", text) == (f"{GIT}@{sha}", "first-commit"), text
    for text in (
        "git:first-commit@3",
        "git:first-commit@1.5.0",
        "block:other/git-course/first-commit",
        # The alias and the repository are not part of the identity.
        "block:git/first-commit",
        "block:first-commit",
    ):
        assert course_map.resolve(courses, "", text) is None, text
    for text in ("own", "block:own", "block:demo/own", "block:acme/demo/own"):
        assert course_map.resolve(courses, "", text) == ("", "own")


def test_a_repo_rename_changes_only_uses(tmp_path: Path, remotes: Path) -> None:
    root, sha = versioned(tmp_path, remotes)
    change(root, "requires: [git:first-commit]", "requires: ['block:acme/git-course/first-commit']")
    course_sources.write_lock(root)
    assert errors_of(root) == []
    before = course_map.load(root)

    (remotes / "elsewhere").mkdir()
    _ = (remotes / f"{GIT}.git").rename(remotes / "elsewhere/new-name.git")
    change(root, f"repo: {GIT}", "repo: elsewhere/new-name")
    course_sources.write_lock(root)

    after = course_map.load(root)
    assert (after["blocks"], after["paths"]) == (before["blocks"], before["paths"])
    assert errors_of(root) == []
    courses = course_map.load_all(root)
    for text in ("git:first-commit", "block:acme/git-course/first-commit"):
        assert course_map.resolve(courses, "", text) == (
            f"elsewhere/new-name@{sha}",
            "first-commit",
        )


def test_an_old_name_cannot_be_used_again(demo: Path) -> None:
    change(demo, "title: {uk: 'own UK', en: 'own EN'}", "title: {uk: a, en: b}, aliases: [own]")
    assert "own: duplicate block id or old name" in errors_of(demo)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("git:first-commit#top", "a whole block"),
        ("git:first-commit?lang=en", "a whole block"),
        ("practice:P-1", "is not a block"),
        ("block:a b", "bad reference"),
    ],
)
def test_requires_takes_whole_blocks_only(demo: Path, text: str, expected: str) -> None:
    change(demo, "requires: [git:first-commit]", f"requires: ['{text}']")
    assert any(expected in error for error in errors_of(demo))


def test_an_alias_cannot_be_a_kind(demo: Path) -> None:
    change(demo, "  git: {repo", "  skill: {repo")
    assert "uses skill: the alias is the name of a kind" in errors_of(demo)


@pytest.mark.parametrize(
    ("own", "shared", "fits"),
    [
        ("CC-BY-SA-4.0", "CC-BY-SA-4.0", True),
        ("CC-BY-SA-4.0", "CC-BY-4.0", True),
        ("CC-BY-4.0", "CC0-1.0", True),
        ("CC-BY-4.0", "CC-BY-SA-4.0", False),
        ("CC0-1.0", "CC-BY-4.0", False),
        ("CC-BY-SA-4.0", "CC-BY-NC-4.0", False),
    ],
)
def test_the_licence_of_a_shared_text_fits_the_course(
    tmp_path: Path, remotes: Path, own: str, shared: str, fits: bool
) -> None:
    source = remotes / f"{GIT}.git"
    # The licence of the block wins over the licence of its course.
    text = manifest("git-course", block("first-commit", more=f", licence: {shared}"), head=SHARED_HEAD)
    write_course(source, text)
    root = consumer(tmp_path / "demo", commit(source))
    change(root, "CC-BY-SA-4.0", own)
    course_sources.write_lock(root)
    mix = f"git-course:first-commit: a {shared} text in a {own} course"
    assert errors_of(root) == ([] if fits else [mix])


def test_a_course_with_shared_blocks_names_its_own_licence(demo: Path) -> None:
    change(demo, "licence: CC-BY-SA-4.0\n", "")
    assert any("names its `licence` and `authors`" in error for error in errors_of(demo))


def test_the_authors_of_a_block_win_over_the_course(tmp_path: Path, remotes: Path) -> None:
    source = remotes / f"{GIT}.git"
    write_course(
        source, manifest("git-course", block("first-commit", more=", authors: Bob"), head=SHARED_HEAD)
    )
    sha = commit(source)
    root = consumer(tmp_path / "demo", sha)
    course_sources.write_lock(root)
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    page = out / "shared" / f"git-course-{sha[:12]}" / "first-commit" / "en.html"
    assert "Authors: Bob." in page.read_text(encoding="utf-8")


def shared_course(remotes: Path, blocks: str, files: dict[str, str] | None = None) -> str:
    """Commit the shared course with these blocks and extra files; return its commit."""
    source = remotes / f"{GIT}.git"
    write_course(source, manifest("git-course", blocks, head=SHARED_HEAD))
    for name, content in (files or {}).items():
        _ = (source / "blocks" / name).write_text(content, encoding="utf-8")
    return commit(source)


@pytest.mark.parametrize("required", ["ghost", "zz:x", "practice:P-1"])
def test_a_broken_requirement_inside_a_shared_course_fails(
    tmp_path: Path, remotes: Path, required: str
) -> None:
    sha = shared_course(remotes, block("first-commit", f"'{required}'"))
    root = consumer(tmp_path / "demo", sha)
    course_sources.write_lock(root)
    assert any(
        error.startswith("git-course:first-commit: requires: ") and required in error
        for error in errors_of(root)
    )
    with pytest.raises(SystemExit, match=required):
        _ = course_site.build_site(root, root / "build" / "site", strict=True)


@pytest.mark.parametrize(
    ("kind", "more", "expected"),
    [
        ("skill", ", url: 'javascript:alert(1)'", "the url is not https"),
        ("nope", "", "nope:P-1 is not one of"),
    ],
)
def test_a_see_link_of_a_shared_block_is_checked(
    tmp_path: Path, remotes: Path, kind: str, more: str, expected: str
) -> None:
    link = ", " + SEE.format(type=kind, more=more)
    root = consumer(
        tmp_path / "demo", shared_course(remotes, block("first-commit", more=link))
    )
    course_sources.write_lock(root)
    assert any(
        error.startswith("git-course:first-commit: see: ") and expected in error
        for error in errors_of(root)
    )
    with pytest.raises(SystemExit, match="see: "):
        _ = course_site.build_site(root, root / "build" / "site", strict=True)


def test_a_public_course_shows_no_private_link_of_a_shared_block(
    tmp_path: Path, remotes: Path
) -> None:
    link = ", " + SEE.format(type="skill", more="")
    root = consumer(
        tmp_path / "demo", shared_course(remotes, block("first-commit", more=link))
    )
    course_sources.write_lock(root)
    assert errors_of(root) == []
    change(root, "language: uk\n", "language: uk\nvisibility: public\n")
    expected = "git-course:first-commit: see: a public course links the private skill:P-1"
    assert expected in errors_of(root)


def test_an_unsafe_see_url_is_never_a_link(tmp_path: Path) -> None:
    link = ", " + SEE.format(type="skill", more=", url: 'javascript:alert(1)'")
    root = tmp_path / "demo"
    write_course(root, manifest("demo", block("own", more=link)))
    assert "own: see: skill:P-1: the url is not https" in errors_of(root)
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    page = (out / "blocks" / "own" / "en.html").read_text(encoding="utf-8")
    assert "About" in page
    assert "javascript:" not in page


@pytest.mark.parametrize(
    ("url", "live"),
    [
        ("https://example.org/a:b", True),
        ("http://example.org", True),
        ("mailto:a@example.org", True),
        ("../own/en.md", True),
        ("#part", True),
        ("page?x=a:b", True),
        ("javascript:alert(1)", False),
        ("JaVaScRiPt:alert(1)", False),
        ("&#106;avascript:alert(1)", False),
        ("data:image/png;base64,AAAA", False),
        ("vbscript:x", False),
        ("file:///etc/passwd", False),
        ("intent://x", False),
        ("vscode://x", False),
    ],
)
def test_only_safe_schemes_become_links_in_a_text(url: str, live: bool) -> None:
    for text, attribute in ((f"[a]({url})", "href="), (f"![a]({url})", "src=")):
        assert (attribute in course_site.render(text)) is live, text


def test_raw_html_in_a_text_is_escaped() -> None:
    assert "<script" not in course_site.render("<script>alert(1)</script>\n\na <img src=x onerror=y>")
    assert "<img" not in course_site.render("a <img src=x onerror=y>")


type Sources = dict[str, dict[str, object]]


def tamper(root: Path, edit: Callable[[Sources], object], *, digest: bool) -> None:
    """Change the lock; with `digest` also write the digest of the changed content."""
    file = root / "course.lock.json"
    lock = json.loads(file.read_text(encoding="utf-8"))
    _ = edit(lock["sources"])
    if digest:
        lock["digest"] = course_map.lock_digest(lock["sources"])
    _ = file.write_text(json.dumps(lock), encoding="utf-8")


def only(sources: Sources) -> dict[str, object]:
    (entry,) = sources.values()
    return entry


@pytest.mark.parametrize(
    ("field", "value"),
    [("licence", "CC0-1.0"), ("authors", "Mallory"), ("blocks", []), ("version", "9.9.9")],
)
def test_an_edited_lock_fails_offline(demo: Path, field: str, value: object) -> None:
    tamper(demo, lambda sources: only(sources).update({field: value}), digest=False)
    with pytest.raises(SystemExit, match="digest"):
        _ = course_check.check(demo)
    with pytest.raises(SystemExit, match="digest"):
        _ = course_site.build_site(demo, demo / "build" / "site")


def test_a_lock_edited_with_its_digest_fails_against_the_source(demo: Path) -> None:
    tamper(demo, lambda sources: only(sources).update({"authors": "Mallory"}), digest=True)
    # Offline nothing can tell: the digest matches the edited content.
    assert errors_of(demo) == []
    assert course.main(["--root", str(demo), "lock", "--check"]) == 1
    assert course.main(["--root", str(demo), "lock", "--check", "--skip-unreadable"]) == 1


def test_an_unreadable_source_is_skipped_only_on_request(
    demo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert course.main(["--root", str(demo), "lock", "--check"]) == 0
    monkeypatch.setenv("COURSE_GIT_BASE", "file:///nowhere")
    monkeypatch.setenv("COURSE_CACHE", str(tmp_path / "empty"))
    with pytest.raises(SystemExit, match="cannot read"):
        _ = course.main(["--root", str(demo), "lock", "--check"])
    assert course.main(["--root", str(demo), "lock", "--check", "--skip-unreadable"]) == 0
    assert "warning: not compared, no access: acme/git-course@" in capsys.readouterr().err


@pytest.mark.parametrize(
    "change_entry",
    [
        {"course": "../../escaped"},
        {"course": "/escaped"},
        {"course": "git-course\n"},
        {"languages": ["../../escaped"]},
        {"blocks": [{"id": "../../escaped"}]},
        {"blocks": "first-commit"},
        {"licence": ""},
        {"format": "course/9"},
    ],
)
def test_a_bad_name_in_the_lock_is_refused_on_load(
    demo: Path, change_entry: dict[str, object]
) -> None:
    tamper(demo, lambda sources: only(sources).update(change_entry), digest=True)
    for strict in (False, True):
        with pytest.raises(SystemExit, match="course.lock.json: "):
            _ = course_site.build_site(demo, demo / "build" / "site", strict=strict)
    assert not list(demo.parent.rglob("escaped*"))


@pytest.mark.parametrize("key", ["", "acme/git-course", "acme/git-course@main", "@" + "a" * 40])
def test_a_lock_key_is_a_repo_at_a_commit(demo: Path, key: str) -> None:
    tamper(demo, lambda sources: sources.update({key: only(sources)}), digest=True)
    with pytest.raises(SystemExit, match="is not <owner>/<repo>@<commit>"):
        _ = course_map.load_all(demo)


def test_no_page_is_written_outside_the_site(tmp_path: Path) -> None:
    out = tmp_path / "site"
    assert course_site.inside(out, out / "a" / "b.html") == out / "a" / "b.html"
    with pytest.raises(SystemExit, match="outside"):
        _ = course_site.inside(out, out / "a" / ".." / ".." / "b.html")
    root = tmp_path / "demo"
    write_course(root, manifest("demo", block("own")))
    change(root, "languages: [uk, en]", "languages: [uk, en, ../../../../escaped]")
    assert "course.yaml: ../../../../escaped: not a lower-case slug" in errors_of(root)
    with pytest.raises(SystemExit, match="outside"):
        _ = course_site.build_site(root, root / "site")
    assert not list(tmp_path.rglob("escaped*"))


def test_an_older_copy_of_an_own_block_in_a_path_fails(tmp_path: Path, remotes: Path) -> None:
    old = remotes / "acme/demo.git"
    write_course(old, manifest("demo", block("base"), head=SHARED_HEAD))
    old_sha = commit(old)
    shared = remotes / f"{GIT}.git"
    uses = f"uses:\n  demo: {{repo: acme/demo, commit: {old_sha}}}\n"
    write_course(
        shared, manifest("git-course", block("first-commit", "demo:base"), head=SHARED_HEAD + uses)
    )
    root = consumer(tmp_path / "demo", commit(shared), path="base, git:first-commit")
    write_course(
        root,
        (root / "course.yaml").read_text(encoding="utf-8").replace("paths:", block("base") + "paths:"),
    )
    course_sources.write_lock(root)
    versions = ", ".join(sorted([old_sha[:12], "this repo"]))
    assert errors_of(root) == [f"path standard: base at two commits: {versions}"]


def test_only_harmless_files_of_a_shared_block_are_copied(
    tmp_path: Path, remotes: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    script = "<script>alert(1)</script>"
    files = {f"first-commit/{name}": script for name in ("x.html", "y.SVG", "z.xhtml", "app.js")}
    sha = shared_course(remotes, block("first-commit"), {**files, "first-commit/a.py": "x = 1\n"})
    root = consumer(tmp_path / "demo", sha)
    course_sources.write_lock(root)
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    folder = out / "shared" / f"git-course-{sha[:12]}" / "first-commit"
    assert sorted(file.name for file in folder.iterdir()) == ["a.py", "en.html", "pack.en.md", "pack.uk.md", "uk.html"]
    assert "file type not copied: app.js, x.html, y.SVG, z.xhtml" in capsys.readouterr().err
    with pytest.raises(SystemExit, match="x.html"):
        _ = course_site.build_site(root, out, strict=True)


def test_a_by_text_may_enter_a_by_sa_course_and_not_the_reverse() -> None:
    assert "CC-BY-4.0" in course_check.LICENCE_MIX["CC-BY-SA-4.0"]
    assert "CC-BY-SA-4.0" not in course_check.LICENCE_MIX["CC-BY-4.0"]


def test_a_missing_commit_of_a_readable_repo_is_an_error(demo: Path, pinned: str) -> None:
    fake = "b" * 40
    change(demo, pinned, fake)
    for text in (demo / "blocks" / "own").glob("*.md"):
        _ = text.write_text(text.read_text(encoding="utf-8").replace(pinned, fake), encoding="utf-8")

    def forge(sources: Sources) -> None:
        sources[f"{GIT}@{fake}"] = {**sources.pop(f"{GIT}@{pinned}"), "authors": "Mallory"}

    tamper(demo, forge, digest=True)
    assert errors_of(demo) == []  # offline nothing can tell
    missing = f"{GIT}@{fake}.*the repository has no such commit"
    for more in ([], ["--skip-unreadable"]):
        with pytest.raises(SystemExit, match=missing):
            _ = course.main(["--root", str(demo), "lock", "--check", *more])
    with pytest.raises(SystemExit, match=missing):
        _ = course_site.build_site(demo, demo / "build" / "site")


def test_two_versions_of_a_renamed_block_in_one_path_fail(
    tmp_path: Path, remotes: Path, pinned: str
) -> None:
    source = remotes / f"{GIT}.git"
    renamed = block("commit-one", more=", aliases: [first-commit]")
    head = f"{SHARED_HEAD}aliases: [git-course]\n"
    write_course(source, manifest("git-lessons", renamed, head=head))
    newer = commit(source)
    root = consumer(tmp_path / "demo", pinned, path="git:first-commit, git2:commit-one")
    change(root, "uses:\n", f"uses:\n  git2: {{repo: {GIT}, commit: {newer}}}\n")
    course_sources.write_lock(root)
    versions = ", ".join(sorted([pinned[:12], newer[:12]]))
    assert errors_of(root) == [
        f"path standard: git-course:first-commit at two commits: {versions}"
    ]


def test_a_cycle_through_a_renamed_block_fails(tmp_path: Path, remotes: Path) -> None:
    old = remotes / "acme/demo.git"
    write_course(old, manifest("demo", block("base"), head=SHARED_HEAD))
    uses = f"uses:\n  demo: {{repo: acme/demo, commit: {commit(old)}}}\n"
    shared = remotes / f"{GIT}.git"
    write_course(
        shared, manifest("git-course", block("first-commit", "demo:base"), head=SHARED_HEAD + uses)
    )
    root = consumer(tmp_path / "demo", commit(shared))
    change(root, "course: demo\n", "course: demo-two\naliases: [demo]\n")
    change(root, "title: {uk: 'own UK'", "aliases: [base], title: {uk: 'own UK'")
    course_sources.write_lock(root)
    assert "cyclic requires: own -> git-course:first-commit -> own" in errors_of(root)


def test_blocks_with_the_same_id_in_two_courses_are_different(
    tmp_path: Path, remotes: Path, pinned: str
) -> None:
    other = remotes / "acme/other.git"
    write_course(other, manifest("other", block("first-commit"), head=SHARED_HEAD))
    root = consumer(tmp_path / "demo", pinned, path="git:first-commit, other:first-commit")
    change(root, "uses:\n", f"uses:\n  other: {{repo: acme/other, commit: {commit(other)}}}\n")
    course_sources.write_lock(root)
    assert errors_of(root) == []


def test_a_public_link_that_is_not_https_is_dead_and_never_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    urls = ("file:///etc/passwd", "http://example.org/p", "")
    links = ", ".join(
        f"{{ref: 'skill:P-{number}', title: {{uk: Про, en: About}}, visibility: public"
        + (f", url: '{url}'}}" if url else "}")
        for number, url in enumerate(urls)
    )
    write_course(tmp_path / "demo", manifest("demo", block("own", more=f", see: [{links}]")))
    opened = MagicMock(side_effect=AssertionError("such a link is never opened"))
    monkeypatch.setattr("urllib.request.urlopen", opened)
    assert course_sources.dead_links(course_map.load(tmp_path / "demo")) == [
        "a public link without a url: not https",
        "file:///etc/passwd: not https",
        "http://example.org/p: not https",
    ]
    opened.assert_not_called()
