"""What a stranger meets first: the site's footer, the checker's language, a new course and its README."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

import course_check
import course_front
import course_map
import course_run
import course_site
from test_course_links import block, manifest, write_course

ROOT = Path(__file__).parent.parent
COPIER = "copier@9.19.1"
NEEDS_COPIER = pytest.mark.skipif(shutil.which("uvx") is None, reason="copier runs through uvx")
PUBLIC = (
    "visibility: public\ntitle: {en: Demo, uk: Демо}\ndescription: {en: About, uk: Про}\n"
    "licence: CC-BY-4.0\nauthors: Acme\nsite: https://courses.test/demo/\nrepository: acme/demo\n"
    "feedback_email: course@example.org\n"
)


def course(root: Path, head: str = "") -> Path:
    write_course(root, manifest("demo", block("one"), head=head))
    return root


def footer(root: Path, page: str) -> str:
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    found = re.search(r"<footer>(.*?)</footer>", (out / page).read_text(encoding="utf-8"), re.DOTALL)
    assert found
    return found[1]


@pytest.mark.parametrize("page", ["index.en.html", "tree.en.html", "blocks/one/en.html"])
def test_every_page_of_a_public_course_links_source_licence_and_report(tmp_path: Path, page: str) -> None:
    shown = footer(course(tmp_path, PUBLIC), page)
    assert '<a href="https://github.com/acme/demo">Source</a>' in shown
    assert '<a href="https://creativecommons.org/licenses/by/4.0/">Licence: CC-BY-4.0</a>' in shown
    assert '<a href="https://github.com/acme/demo/issues/new/choose">Report or suggest</a>' in shown


def test_a_private_course_links_no_repository(tmp_path: Path) -> None:
    head = "licence: CC-BY-4.0\nrepository: acme/demo\n"
    shown = footer(course(tmp_path, head), "index.en.html")
    assert "github.com" not in shown
    assert "Licence: CC-BY-4.0" in shown


@pytest.mark.parametrize(
    ("environment", "expected"),
    [
        ({}, "uk"),
        ({"LANG": "C.UTF-8"}, "uk"),
        ({"LANG": "en_US.UTF-8"}, "en"),
        ({"LANG": "uk_UA.UTF-8", "LC_ALL": "en_GB.UTF-8"}, "en"),
        ({"LANG": "fr_FR.UTF-8"}, "uk"),
        ({"LANG": "en_US.UTF-8", "COURSE_LANG": "uk"}, "uk"),
    ],
)
def test_the_checker_answers_in_the_language_of_the_reader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, environment: dict[str, str], expected: str
) -> None:
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    assert course_run.Work(course(tmp_path), "").lang == expected


def test_the_asked_language_wins_over_the_reader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    assert course_run.Work(course(tmp_path), "uk").lang == "uk"


def new_course(tmp_path: Path, *answers: str) -> Path:
    template, out = tmp_path / "template", tmp_path / "course"
    ignore = shutil.ignore_patterns("__pycache__")
    _ = shutil.copytree(ROOT / "template", template / "template", ignore=ignore)
    _ = shutil.copy(ROOT / "copier.yml", template)
    given = [part for answer in ("name=demo", "title=Demo", *answers) for part in ("-d", answer)]
    command = ["uvx", COPIER, "copy", "--defaults", "--quiet", *given, str(template), str(out)]
    _ = subprocess.run(command, check=True, capture_output=True, timeout=300)
    return out


def owned_text(root: Path) -> str:
    """Return the files of a new course that say whose it is."""
    files = [root / "README.md", root / "course.yaml", *root.glob("LICENSE*"), *root.glob("blocks/*/*.md")]
    text = "\n".join(file.read_text(encoding="utf-8") for file in files)
    # The licence credit of the look the tools ship is no claim on the course.
    return text.replace("evocaslab/ui", "")


@NEEDS_COPIER
def test_a_new_course_names_nothing_of_ours_without_an_owner(tmp_path: Path) -> None:
    made = owned_text(new_course(tmp_path))
    assert "evocas" not in made.lower()
    assert "git clone" not in made
    assert "Copyright (c) 2026 the authors of Demo" in made


@NEEDS_COPIER
def test_a_new_course_names_the_owner_and_authors_answered(tmp_path: Path) -> None:
    made = owned_text(new_course(tmp_path, "owner=acme", "authors=Ada Lovelace"))
    assert "evocas" not in made.lower()
    assert "git clone https://github.com/acme/demo.git" in made
    assert "authors: \"Ada Lovelace\"" in made
    assert "Copyright (c) 2026 Ada Lovelace" in made


@NEEDS_COPIER
def test_a_course_of_our_organisation_keeps_its_holder(tmp_path: Path) -> None:
    made = owned_text(new_course(tmp_path, "owner=evocaslab-i-education"))
    assert "Copyright (c) 2026 EvoCASLab" in made


@NEEDS_COPIER
@pytest.mark.parametrize("toolchain", ["python", "rust"])
def test_the_readme_of_a_new_course_serves_the_learner_first(tmp_path: Path, toolchain: str) -> None:
    root = new_course(tmp_path, "owner=acme", f"toolchain={toolchain}")
    readme = (root / "README.md").read_text(encoding="utf-8")
    learner, _, authors = readme.partition("\n## Work on the course\n")
    assert "\n## Start here\n" in learner
    assert "uv run --script tools/course.py check intro/1" in learner
    assert "just check" not in learner
    assert "just check" in authors
    assert course_front.readme_warnings(root) == []
    assert course_front.first_lesson_warnings(root, course_map.load(root)) == []


def test_a_public_course_is_told_what_its_front_door_lacks(tmp_path: Path) -> None:
    write_course(
        tmp_path,
        manifest(
            "demo",
            block("one"),
            "\n  - {id: standard, title: {uk: S, en: S}, blocks: [one]}",
            PUBLIC.replace("feedback_email: course@example.org\n", ""),
        ),
    )
    root = tmp_path
    _ = (root / "README.md").write_text("# Demo\n\nRun `just check`, the gate.\n", encoding="utf-8")
    _ = (root / "blocks" / "one" / "en.md").write_text(
        "# one\n\n`uv run --script tools/course.py check one/1`\n", encoding="utf-8"
    )
    warnings = "\n".join(course_check.check(root)[1])
    assert "README.md: no first passing check" in warnings
    assert "README.md: `just check` comes before the learner's steps" in warnings
    assert "blocks/one: the first lesson does not say how to get the course folder" in warnings
    assert "course.yaml: no feedback_email" in warnings


def test_a_private_course_is_not_told(tmp_path: Path) -> None:
    root = course(tmp_path)
    assert course_front.front_warnings(root, course_map.load(root)) == []


def test_the_front_door_and_going_public_name_each_other(tmp_path: Path) -> None:
    text = (ROOT / "template" / "docs" / "going-public.md").read_text(encoding="utf-8")
    assert "tools/course_front.py" in text
    assert "Start here" in text
    root = course(tmp_path, PUBLIC.replace("feedback_email: course@example.org\n", ""))
    warnings = course_front.front_warnings(root, course_map.load(root))
    assert warnings
    assert all(warning.endswith("(docs/going-public.md)") for warning in warnings)
