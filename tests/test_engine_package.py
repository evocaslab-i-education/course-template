"""The course tool as a pinned dependency: a course checks itself with no engine files of its own.

The dependency is the source archive of one commit, as GitHub serves it for
`https://github.com/<owner>/course-template/archive/<commit>.zip`; here `git archive` writes it, so
the test needs no push. What is tested is the commit, not the working tree.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
COPIER = "copier@9.19.1"
NAME = "evocaslab-course-tool"
# The launcher keeps `tools/course.py`, which lesson texts and editor buttons name.
LAUNCHER = '''"""Start the course tool that uv.lock pins."""

import sys

del sys.path[0]  # this file is also named course.py
from course import main

sys.exit(main())
'''


def run(folder: Path, *command: str) -> str:
    environment = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
    done = subprocess.run(command, cwd=folder, capture_output=True, text=True, check=False, timeout=600, env=environment)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


@pytest.fixture(scope="module")
def course(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A new Python course whose `tools/` is gone and whose uv.lock pins the tool."""
    folder = tmp_path_factory.mktemp("engine")
    archive, made = folder / "engine.zip", folder / "scratch"
    _ = run(ROOT, "git", "archive", "--format=zip", "--prefix=engine/", "-o", str(archive), "HEAD")
    answers = ["-d", "name=scratch", "-d", "title=Scratch", "-d", "toolchain=python"]
    _ = run(folder, "uvx", COPIER, "copy", "--defaults", "--vcs-ref=HEAD", *answers, str(ROOT), str(made))
    shutil.rmtree(made / "tools")
    pyproject = made / "pyproject.toml"
    text = pyproject.read_text("utf-8").replace("dev = [\n", f'dev = [\n    "{NAME} @ {archive.as_uri()}",\n', 1)
    _ = pyproject.write_text(text, "utf-8")
    _ = run(made, "git", "init", "--quiet")
    return made


@pytest.mark.skipif(shutil.which("uvx") is None, reason="needs uv")
def test_a_course_without_engine_files_checks_itself_and_its_exercises(course: Path) -> None:
    assert "course check: 0 errors" in run(course, "uv", "run", "course", "check")
    assert not (course / "tools").exists()
    # The course's own pytest loads the plugin of the reasons from the installed tool.
    _ = run(course, "uv", "run", "python", "-c", "import course_why, judge")
    done = subprocess.run(
        ["uv", "run", "course", "check", "intro", "--lang", "en"], cwd=course, capture_output=True, text=True, check=False
    )
    assert "exercise 1" in done.stdout.lower(), done.stdout + done.stderr
    assert f"/archive" in (course / "uv.lock").read_text("utf-8") or NAME in (course / "uv.lock").read_text("utf-8")


@pytest.mark.skipif(shutil.which("uvx") is None, reason="needs uv")
def test_after_the_first_run_no_network_is_needed(course: Path) -> None:
    assert "course check: 0 errors" in run(course, "uv", "run", "--offline", "course", "check")


@pytest.mark.skipif(shutil.which("uvx") is None, reason="needs uv")
def test_the_old_command_still_works_through_a_launcher(course: Path) -> None:
    (course / "tools").mkdir(exist_ok=True)
    _ = (course / "tools" / "course.py").write_text(LAUNCHER, "utf-8")
    assert "course check: 0 errors" in run(course, "uv", "run", "--script", "tools/course.py", "check")
    shutil.rmtree(course / "tools")
