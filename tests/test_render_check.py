"""`scripts/render-check.sh` leaves no rendered course behind, with stand-ins for copier and the gate."""

from __future__ import annotations

import os
import signal
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "render-check.sh"
FOLDERS = "course-render.*"

# The gate of a course: notes how many rendered courses exist, then does what the test asks.
GATE = """#!/bin/sh
ls -d "$TMPDIR"/course-render.* | wc -l >>"$SEEN"
case "${GATE:-pass}" in
  fail) echo "the gate says why"; exit 1 ;;
  INT|TERM) kill -"$GATE" 0 ;;
esac
"""


def run(tmp_path: Path, *toolchains: str, **env: str) -> subprocess.CompletedProcess[str]:
    """Run the script in its own process group, so that a signal reaches what Ctrl+C would."""
    bin_, temporary = tmp_path / "bin", tmp_path / "tmp"
    bin_.mkdir()
    temporary.mkdir()
    for name, content in (("uvx", "#!/bin/sh\n"), ("uv", "#!/bin/sh\n"), ("cargo", "#!/bin/sh\n"), ("npx", "#!/bin/sh\n"), ("just", GATE)):
        program = bin_ / name
        _ = program.write_text(content, "utf-8")
        program.chmod(0o755)
    return subprocess.run(
        ["bash", str(SCRIPT), *toolchains],
        env=os.environ
        | {"PATH": f"{bin_}:{os.environ['PATH']}", "TMPDIR": str(temporary), "SEEN": str(tmp_path / "seen")}
        | env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
        start_new_session=True,
        preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
    )


def left(tmp_path: Path) -> list[Path]:
    return list((tmp_path / "tmp").glob(FOLDERS))


def test_a_pass_leaves_nothing_and_holds_one_folder_at_a_time(tmp_path: Path) -> None:
    done = run(tmp_path)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "seen").read_text().split() == ["1", "1"]
    assert left(tmp_path) == []


def test_a_failure_prints_its_output_and_leaves_nothing(tmp_path: Path) -> None:
    done = run(tmp_path, GATE="fail")
    assert done.returncode == 1
    assert "the gate says why" in done.stdout
    assert left(tmp_path) == []


@pytest.mark.parametrize("name", ["INT", "TERM"])
def test_a_stopped_run_leaves_nothing(tmp_path: Path, name: str) -> None:
    done = run(tmp_path, GATE=name)
    assert done.returncode != 0
    assert (tmp_path / "seen").read_text().split() == ["1"]
    assert left(tmp_path) == []


@pytest.mark.parametrize("gate", ["pass", "fail"])
def test_keep_leaves_the_folders_and_names_them(tmp_path: Path, gate: str) -> None:
    done = run(tmp_path, "python", GATE=gate, KEEP="1")
    [kept] = left(tmp_path)
    assert f"kept: {kept}" in done.stdout
