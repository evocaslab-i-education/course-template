"""The secret scan config of a course allows the UI kit's checksum line and nothing else."""

from __future__ import annotations

import secrets
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

TEMPLATE = Path(__file__).parent.parent / "template"
CONFIG = TEMPLATE / ".gitleaks.toml"
KIT = TEMPLATE / "tools" / "course_ui" / "kit.json"


def test_the_config_keeps_the_default_rules_and_allows_one_line_of_one_file() -> None:
    config = tomllib.loads(CONFIG.read_text("utf-8"))

    assert config["extend"] == {"useDefault": True}
    [allow] = config["allowlists"]
    assert allow["targetRules"] == ["generic-api-key"]
    assert allow["condition"] == "AND"
    assert allow["paths"] == [r"^tools/course_ui/kit\.json$"]


def scan(course: Path) -> subprocess.CompletedProcess[str]:
    command = ["gitleaks", "dir", "--redact", "--no-banner", "--verbose", "--config", ".gitleaks.toml", "."]
    return subprocess.run(command, cwd=course, capture_output=True, text=True, check=False, timeout=60)


@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="no gitleaks")
def test_the_kit_manifest_passes_and_an_invented_key_in_it_is_caught(tmp_path: Path) -> None:
    kit = tmp_path / "tools" / "course_ui" / "kit.json"
    kit.parent.mkdir(parents=True)
    _ = shutil.copy(CONFIG, tmp_path)
    _ = shutil.copy(KIT, kit)
    clean = scan(tmp_path)
    assert clean.returncode == 0, clean.stdout + clean.stderr

    # Made at run time, so no key-like text is stored in the repo.
    lines = kit.read_text("utf-8").splitlines(keepends=True)
    lines.insert(2, f'  "api_key": "{secrets.token_hex(30)}",\n')
    _ = kit.write_text("".join(lines), encoding="utf-8")
    caught = scan(tmp_path)
    assert caught.returncode == 1, caught.stdout + caught.stderr
    assert "generic-api-key" in caught.stdout
