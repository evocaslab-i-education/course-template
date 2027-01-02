"""`course.py public`: what the lock calls public is so at its pin, and online it opens for a visitor."""

import json
import sys
from pathlib import Path
from urllib.error import URLError

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "template" / "tools"))

import course
import course_map
import course_site
import course_sources
from test_course_closed import PUBLIC, answers, publish
from test_course_links import GIT, block, change, consumer, manifest, remotes, write_course

__all__ = ["remotes"]

BLOCKS = block("what-is-git") + block("first-commit", "what-is-git")


@pytest.fixture
def demo(tmp_path: Path, remotes: Path) -> Path:
    """A public course that uses a public one, locked."""
    root = consumer(tmp_path / "demo", publish(remotes, public=True, blocks=BLOCKS))
    change(root, "language: uk\n", PUBLIC)
    course_sources.write_lock(root)
    return root


def wrongly_public(root: Path, remotes: Path) -> None:
    """Lock a private course and let the lock call it public, with a right digest."""
    _ = consumer(root, publish(remotes, public=False, blocks=BLOCKS))
    course_sources.write_lock(root)
    file = root / "course.lock.json"
    lock = json.loads(file.read_text(encoding="utf-8"))
    for source in lock["sources"].values():
        source |= {"visibility": "public", "licence": "CC-BY-SA-4.0", "authors": "Acme"}
    lock["digest"] = course_map.lock_digest(lock["sources"])
    _ = file.write_text(json.dumps(lock), encoding="utf-8")


def public(root: Path, *more: str) -> int:
    return course.main(["--root", str(root), "public", *more])


def test_offline_the_declaration_is_compared_with_the_pin(
    demo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    opener = answers(monkeypatch, "nothing")
    monkeypatch.setenv("COURSE_GIT_BASE", "file:///nowhere")
    assert public(demo) == 0
    opener.assert_not_called()
    told = capsys.readouterr()
    # The pin agrees; that the two repositories open is another question.
    assert told.out == "course public: 2 declared public, 0 errors, 1 not proven\n"
    assert "not proven: that they open for a visitor: run `course.py public --online`" in told.err


def test_a_lock_that_calls_a_private_course_public_is_refused(
    tmp_path: Path, remotes: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "demo"
    wrongly_public(root, remotes)
    assert public(root) == 1
    assert f"{GIT}: the lock says public, its course.yaml at" in capsys.readouterr().err


def test_the_site_does_not_copy_a_text_against_the_word_of_its_course(tmp_path: Path, remotes: Path) -> None:
    root = tmp_path / "demo"
    wrongly_public(root, remotes)
    with pytest.raises(SystemExit, match="the lock says public"):
        _ = course_site.build_site(root, root / "build" / "site")
    assert not (root / "build" / "site" / "shared").exists()


def test_a_pin_that_is_not_here_is_not_proven_and_fails_online(
    demo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = answers(monkeypatch, "nothing")
    monkeypatch.setenv("COURSE_CACHE", str(tmp_path / "empty"))
    monkeypatch.setenv("COURSE_GIT_BASE", "file:///nowhere")
    assert public(demo) == 0
    told = capsys.readouterr()
    assert told.out.endswith("0 errors, 2 not proven\n")
    assert f"not proven: {GIT}: its pin is not on this machine" in told.err
    assert public(demo, "--online") == 1
    assert f"{GIT}: its pin cannot be read" in capsys.readouterr().err


def test_online_all_that_is_declared_public_opens(
    demo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    opener = answers(monkeypatch, "nothing")
    assert public(demo, "--online") == 0
    assert opener.call_count == 2
    assert capsys.readouterr().out == "course public: 2 declared public, 0 errors, 0 not proven\n"


@pytest.mark.parametrize("hidden", ["acme/demo", GIT])
def test_online_a_404_fails(demo: Path, hidden: str, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = answers(monkeypatch, hidden)
    assert public(demo, "--online") == 1


@pytest.mark.parametrize("error", [URLError("no network"), TimeoutError(), ConnectionResetError()])
def test_no_answer_is_no_proof(demo: Path, error: Exception, monkeypatch: pytest.MonkeyPatch) -> None:
    answers(monkeypatch, "nothing").side_effect = error
    assert public(demo, "--online") == 1


def test_a_public_course_without_a_repository_is_no_proof(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = answers(monkeypatch, "nothing")
    root = tmp_path / "demo"
    write_course(root, manifest("demo", block("own"), head="visibility: public\n"))
    assert public(root, "--online") == 1
    assert "course.yaml names no `repository`" in capsys.readouterr().err


def test_a_course_with_nothing_public_has_nothing_to_prove(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "demo"
    write_course(root, manifest("demo", block("own")))
    assert public(root) == public(root, "--online") == 0
    assert "0 declared public, 0 errors, 0 not proven" in capsys.readouterr().out


def test_the_gate_and_the_pages_workflow_run_it() -> None:
    for tool in ("python", "rust"):
        gate = (ROOT / "template" / f"{{% if toolchain == '{tool}' %}}justfile{{% endif %}}").read_text(
            encoding="utf-8"
        )
        assert "tools/course.py public\n" in gate.partition("\ncheck:\n")[2].partition("\n\n")[0]
    pages = (ROOT / "template/.github/workflow-drafts/pages.yml").read_text(encoding="utf-8")
    assert pages.index("course.py public --online") < pages.index("course.py site --strict")
