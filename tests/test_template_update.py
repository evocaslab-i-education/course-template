"""`copier update` leaves a course's blocks alone: the sample block is written for a new course only."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
COPIER = "copier@9.19.1"
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "core.hooksPath=/dev/null"]


def run(folder: Path, *command: str) -> None:
    done = subprocess.run(command, cwd=folder, capture_output=True, text=True, check=False, timeout=300)
    assert done.returncode == 0, done.stdout + done.stderr


def commit(folder: Path) -> None:
    run(folder, *GIT, "add", "-A")
    run(folder, *GIT, "commit", "--quiet", "-m", "step")


@pytest.mark.skipif(shutil.which("uvx") is None, reason="copier runs through uvx")
def test_an_update_does_not_add_the_sample_block_back(tmp_path: Path) -> None:
    template, course = tmp_path / "template-repo", tmp_path / "course"
    ignore = shutil.ignore_patterns("__pycache__")
    _ = shutil.copytree(ROOT / "template", template / "template", ignore=ignore)
    _ = shutil.copy(ROOT / "copier.yml", template)
    run(template, "git", "init", "--quiet")
    commit(template)
    answers = ["-d", "name=demo", "-d", "title=Demo", "-d", "toolchain=python"]
    run(tmp_path, "uvx", COPIER, "copy", "--defaults", "--vcs-ref=HEAD", *answers, str(template), str(course))
    assert (course / "blocks" / "intro").is_dir()

    shutil.rmtree(course / "blocks" / "intro")
    run(course, "git", "init", "--quiet")
    commit(course)
    _ = (template / "template" / "tools" / "later.txt").write_text("later\n", encoding="utf-8")
    commit(template)
    run(course, "uvx", COPIER, "update", "--defaults", "--vcs-ref=HEAD")

    assert (course / "tools" / "later.txt").is_file()
    assert not (course / "blocks" / "intro").exists()
