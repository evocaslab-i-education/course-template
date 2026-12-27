"""The course tool as a pinned dependency: a course checks itself with no copy of it.

`scripts/switch_engine.py --archive` is what a course runs for a trial: the archive is what GitHub
serves for a commit, written here by `git archive`, so the test needs no push. What is tested is
the commit, not the working tree.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
COPIER = "copier@9.19.1"
NAME = "evocaslab-course-tool"

pytestmark = pytest.mark.skipif(shutil.which("uvx") is None, reason="needs uv")


def started(folder: Path, *command: str, **more: str) -> subprocess.CompletedProcess[str]:
    environment = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"} | more
    return subprocess.run(command, cwd=folder, capture_output=True, text=True, check=False, timeout=600, env=environment)


def run(folder: Path, *command: str, **more: str) -> str:
    done = started(folder, *command, **more)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def switched(folder: Path, toolchain: str) -> Path:
    """Return a new course that was switched to the package."""
    archive, made = folder / "engine.zip", folder / "scratch"
    _ = run(ROOT, "git", "archive", "--format=zip", "--prefix=engine/", "-o", str(archive), "HEAD")
    answers = ["-d", "name=scratch", "-d", "title=Scratch", "-d", f"toolchain={toolchain}"]
    _ = run(folder, "uvx", COPIER, "copy", "--defaults", "--vcs-ref=HEAD", *answers, str(ROOT), str(made))
    _ = run(made, "git", "init", "--quiet")
    _ = run(ROOT, "uv", "run", "--script", "scripts/switch_engine.py", str(made), "--archive", str(archive))
    return made


@pytest.fixture(scope="module")
def course(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return switched(tmp_path_factory.mktemp("engine"), "python")


def test_a_switched_course_holds_two_small_launchers_and_no_engine(course: Path) -> None:
    assert sorted(file.name for file in (course / "tools").iterdir()) == ["course.py"]
    assert "course check: 0 errors" in run(course, "uv", "run", "--script", "course", "check")
    assert "tools/course.py" not in (course / "blocks" / "intro" / "en.md").read_text("utf-8")
    # The course's own pytest loads the plugin of the reasons from the installed tool.
    _ = run(course, "uv", "run", "python", "-c", "import course_why, judge")
    lock = (course / "uv.lock").read_text("utf-8")
    assert f'name = "{NAME}"' in lock
    assert "sha256:" in lock


@pytest.mark.parametrize("command", ["course", "tools/course.py"])
def test_an_exercise_is_checked_by_either_name(course: Path, command: str) -> None:
    done = started(course, "uv", "run", "--script", command, "check", "intro", "--lang", "en")
    assert "Exercise 1" in done.stdout, done.stdout + done.stderr
    assert "ModuleNotFoundError" not in done.stdout + done.stderr


def test_after_the_first_run_no_network_is_needed(course: Path) -> None:
    out = run(course, "uv", "run", "--offline", "--script", "course", "check", UV_OFFLINE="1")
    assert "course check: 0 errors" in out


def test_a_first_start_without_network_says_why(course: Path, tmp_path: Path) -> None:
    fresh = tmp_path / "fresh"
    _ = shutil.copytree(course, fresh, ignore=shutil.ignore_patterns(".venv"))
    done = started(fresh, "uv", "run", "--script", "course", "check", UV_OFFLINE="1", UV_CACHE_DIR=str(tmp_path / "c"))
    assert done.returncode == 2, done.stdout + done.stderr
    assert "it needs the network" in done.stderr
    assert "потрібна мережа" in done.stderr
    assert "Traceback" not in done.stderr


def test_a_changed_archive_is_refused(course: Path, tmp_path: Path) -> None:
    fresh = tmp_path / "fresh"
    _ = shutil.copytree(course, fresh, ignore=shutil.ignore_patterns(".venv"))
    with zipfile.ZipFile(fresh / ".engine" / "course-tool.zip", "a") as archive:
        archive.writestr("engine/added.txt", "changed")
    done = started(fresh, "uv", "run", "--script", "course", "check", UV_CACHE_DIR=str(tmp_path / "c"))
    assert done.returncode == 2
    assert "Hash mismatch" in done.stderr


def test_a_rust_course_gets_a_pyproject_and_checks_itself(tmp_path: Path) -> None:
    made = switched(tmp_path, "rust")
    assert (made / "pyproject.toml").is_file()
    assert "course check: 0 errors" in run(made, "uv", "run", "--script", "course", "check")
