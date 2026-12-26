"""The "Report or suggest" link of a public course, the keys it needs, its issue form and `author` in tree.json."""

import html
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml

import course_check
import course_map
import course_site
from test_course_links import block, manifest, write_course

FORM = Path(__file__).parent.parent / "template" / ".github" / "ISSUE_TEMPLATE" / "lesson.yml"
SITE = "site: https://example.org/course/\n"
PUBLIC = (
    "visibility: public\ntitle: {en: Demo, uk: Демо}\ndescription: {en: About, uk: Про}\n"
    "licence: CC-BY-4.0\nauthors: EvoCASLab\n" + SITE
)
ANSWERS = "owner: example-org\nname: demo\n"
CHANGE = "{{version: {0}, date: 2026-12-0{0}, kind: fix, text: {{uk: Уточнення, en: Clearer}}}}"
VERSIONED = f", version: 3, changes: [{CHANGE.format(2)}, {CHANGE.format(3)}]"


def course(root: Path, head: str, answers: str | None = ANSWERS) -> Path:
    write_course(root, manifest("demo", block("one", more=VERSIONED), head=head))
    if answers is not None:
        _ = (root / ".copier-answers.yml").write_text(answers, encoding="utf-8")
    return root


def lesson_page(root: Path, lang: str = "en") -> str:
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    return (out / "blocks" / "one" / f"{lang}.html").read_text(encoding="utf-8")


def report_links(page: str) -> list[str]:
    found = re.search(r'<p class="report">(.*?)</p>', page)
    return [html.unescape(url) for url in re.findall(r'href="([^"]+)"', found[1])] if found else []


@pytest.mark.parametrize("lang", ["uk", "en"])
def test_a_lesson_of_a_public_course_links_the_prefilled_form(tmp_path: Path, lang: str) -> None:
    page = lesson_page(course(tmp_path, PUBLIC), lang)
    assert "Report or suggest · Повідомити або запропонувати</a>" in page
    (link,) = report_links(page)
    parts = urlsplit(link)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == "https://github.com/example-org/demo/issues/new"
    assert "page=https%3A%2F%2Fexample.org%2Fcourse%2Fblocks%2Fone%2F" in parts.query
    assert parse_qs(parts.query) == {
        "template": ["lesson.yml"],
        "lesson": ["one"],
        "version": ["3"],
        "page": [f"https://example.org/course/blocks/one/{lang}.html"],
    }


def test_the_form_has_a_field_for_every_value_of_the_link(tmp_path: Path) -> None:
    (link,) = report_links(lesson_page(course(tmp_path, PUBLIC)))
    form = yaml.safe_load(FORM.read_text(encoding="utf-8"))
    fields = {item["id"]: item["type"] for item in form["body"] if "id" in item}
    asked = set(parse_qs(urlsplit(link).query)) - {"template"}
    assert {name: fields[name] for name in asked} == dict.fromkeys(asked, "input")
    assert set(fields) - asked == {"report", "kind"}


def test_a_private_course_has_no_link_and_needs_nothing_more(tmp_path: Path) -> None:
    root = course(tmp_path, "feedback_email: course@example.org\n")
    assert course_check.check(root)[0] == []
    assert report_links(lesson_page(root)) == []


def test_an_address_adds_an_e_mail_link(tmp_path: Path) -> None:
    root = course(tmp_path, PUBLIC + "feedback_email: course@example.org\n")
    _, mail = report_links(lesson_page(root))
    assert mail == "mailto:course@example.org?subject=demo%3A%20one%20%28version%203%29"


def test_the_repository_of_course_yaml_wins(tmp_path: Path) -> None:
    (link,) = report_links(lesson_page(course(tmp_path, PUBLIC + "repository: other/place\n")))
    assert link.startswith("https://github.com/other/place/issues/new?")


def test_a_public_course_passes_with_all_keys(tmp_path: Path) -> None:
    assert course_check.check(course(tmp_path, PUBLIC))[0] == []


@pytest.mark.parametrize("key", ["site", "title", "description", "licence"])
def test_a_public_course_needs_each_key(tmp_path: Path, key: str) -> None:
    head = "".join(line for line in PUBLIC.splitlines(keepends=True) if not line.startswith(f"{key}:"))
    root = course(tmp_path, head)
    assert f"course.yaml: a public course needs `{key}`" in course_check.check(root)[0]
    with pytest.raises(SystemExit, match=f"needs `{key}`"):
        _ = course_site.build_site(root, root / "build" / "site", strict=True)


@pytest.mark.parametrize("answers", [None, "owner: example-org\n", "name: [\n  x]\nowner: o\n", "- a\n"])
def test_a_public_course_needs_a_repository(tmp_path: Path, answers: str | None) -> None:
    errors = course_check.check(course(tmp_path, PUBLIC, answers))[0]
    assert any("needs `repository: <owner>/<name>`" in error for error in errors)


def test_a_bad_address_is_refused(tmp_path: Path) -> None:
    root = course(tmp_path, "feedback_email: 'someone?cc=x'\n")
    assert any("feedback_email is not an e-mail address" in error for error in course_check.check(root)[0])


def test_the_tree_names_the_author(tmp_path: Path) -> None:
    root = course(tmp_path, PUBLIC)
    assert course_map.load(root)["authors"] == "EvoCASLab"
    _ = course_site.build_site(root, root / "build" / "site")
    tree = json.loads((root / "build" / "site" / "tree.json").read_text(encoding="utf-8"))
    assert tree["author"] == "EvoCASLab"
