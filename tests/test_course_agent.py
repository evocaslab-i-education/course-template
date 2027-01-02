"""`check --json` and `agent-help`: what a program or an AI agent reads."""

import json
from pathlib import Path

import pytest
from test_course_links import block, manifest, write_course
from test_course_tool import edit, root

import course
import course_check

__all__ = ["root"]  # the fixture of a valid course


def report(folder: Path, capsys: pytest.CaptureFixture[str]) -> tuple[int, dict[str, object]]:
    status = course.main(["--root", str(folder), "check", "--json"])
    return status, json.loads(capsys.readouterr().out)


def test_a_valid_course_is_ok_and_keeps_its_warnings(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    status, found = report(root, capsys)
    assert status == 0
    assert (found["schema_version"], found["ok"], found["errors"]) == (1, True, 0)
    assert found["warnings"] == len(course_check.check(root)[1])


def test_findings_are_those_of_check_with_a_group_and_a_place(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = (root / "blocks" / "two" / "uk.md").write_text("# two\n\n> old\n", encoding="utf-8")
    edit(root, "provides: [b]", "provides: []")
    status, found = report(root, capsys)
    errors, warnings = course_check.check(root)
    rows = found["findings"]
    assert status == 1
    assert [row["message"] for row in rows] == errors + warnings
    by_message = {row["message"]: (row["code"], row["file"], row["line"]) for row in rows}
    assert by_message["two/uk.md: stale 'you need first' box"] == ("block", "blocks/two/uk.md", 3)
    assert by_message["two: provides nothing"] == ("course", "course.yaml", None)


def test_a_path_out_of_order_is_an_order_finding(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = "\n  - {id: standard, title: {uk: S, en: S}, blocks: [two, one]}"
    write_course(tmp_path, manifest("demo", block("one") + block("two", "one"), path))
    rows = report(tmp_path, capsys)[1]["findings"]
    codes = {row["message"]: row["code"] for row in rows}
    assert codes["path standard: two stands before one, which it requires"] == "order"


def test_broken_yaml_is_a_finding_with_its_line(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _ = (root / "course.yaml").write_text("format: course/1\nblocks: [\n", encoding="utf-8")
    status, found = report(root, capsys)
    [row] = found["findings"]
    assert status == 1
    assert (row["code"], row["file"], row["line"]) == ("load", "course.yaml", 3)


def test_agent_help_names_the_json_contract(capsys: pytest.CaptureFixture[str]) -> None:
    assert course.main(["agent-help"]) == 0
    text = capsys.readouterr().out
    assert all(word in text for word in ("check [--json]", "schema_version", "Exit codes"))
