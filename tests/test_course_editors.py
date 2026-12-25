"""The run buttons of VS Code, Zed and JetBrains IDEs in a rendered course."""

from __future__ import annotations

import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
TOOL = ["run", "--quiet", "--script", "tools/course.py"]


def render(folder: Path, toolchain: str) -> Path:
    """Render a course from the files as they are now, committed or not."""
    template, course = folder / "template-repo", folder / "course"
    ignore = shutil.ignore_patterns("__pycache__")
    _ = shutil.copytree(ROOT / "template", template / "template", ignore=ignore)
    _ = shutil.copy(ROOT / "copier.yml", template)
    answers = ["-d", "name=demo", "-d", "title=Demo", "-d", f"toolchain={toolchain}"]
    _ = subprocess.run(
        ["uvx", "copier@9.19.1", "copy", "--defaults", "--quiet", *answers, str(template), str(course)],
        check=True,
        capture_output=True,
        timeout=300,
    )
    return course


@pytest.mark.skipif(shutil.which("uvx") is None, reason="copier runs through uvx")
@pytest.mark.parametrize("toolchain", ["python", "rust"])
def test_every_editor_calls_the_one_command(tmp_path: Path, toolchain: str) -> None:
    course = render(tmp_path, toolchain)

    vscode = json.loads((course / ".vscode/tasks.json").read_text("utf-8"))["tasks"]
    own = {task["label"]: task for task in vscode if task["label"].startswith("course: ")}
    check = own["course: check this exercise"]
    assert [check["command"], *check["args"]] == ["uv", *TOOL, "check", "${relativeFile}"]
    assert check["group"] == {"kind": "build", "isDefault": True}
    assert [t for t in vscode if isinstance(t.get("group"), dict) and t["group"]["kind"] == "build"] == [check]
    assert own["course: next exercise"]["args"][-1] == "next"
    assert own["course: hint for this exercise"]["args"][-2:] == ["hint", "${relativeFile}"]

    zed = {task["label"]: task for task in json.loads((course / ".zed/tasks.json").read_text("utf-8"))}
    check = zed["course: check this exercise"]
    assert [check["command"], *check["args"]] == ["uv", *TOOL, "check", "$ZED_RELATIVE_FILE"]
    assert check["save"] == "current"
    assert set(zed) == set(own)

    texts = {}
    for file in (course / ".idea/runConfigurations").glob("*.xml"):
        configuration = ET.parse(file).find("configuration")
        assert configuration is not None
        assert configuration.get("type") == "ShConfigurationType"
        options = {o.get("name"): o.get("value") for o in configuration.findall("option")}
        assert options["SCRIPT_WORKING_DIRECTORY"] == "$PROJECT_DIR$"
        assert options["INTERPRETER_PATH"] == ""
        texts[configuration.get("name")] = options["SCRIPT_TEXT"]
    command = " ".join(["uv", *TOOL])
    assert sorted(texts.values()) == [f"{command} check --saved", f"{command} hint --saved", f"{command} next"]

    recommended = json.loads((course / ".vscode/extensions.json").read_text("utf-8"))["recommendations"]
    assert ("rust-lang.rust-analyzer" if toolchain == "rust" else "ms-python.python") in recommended
    assert (course / ".vscode/settings.json").exists() == (toolchain == "python")
    assert ET.parse(course / ".idea/externalDependencies.xml").find(".//plugin") is not None
    for file in [*course.rglob(".vscode/*"), *course.rglob(".zed/*"), *course.rglob(".idea/**/*.xml")]:
        text = file.read_text("utf-8")
        assert "/home/" not in text
        assert str(tmp_path) not in text
