"""A topic that comes back (`deepens`): the check, the two pages and the packs."""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_agent
import course_check
import course_map
import course_site
import course_study
from test_course_links import (
    block,
    change,
    commit,
    consumer,
    errors_of,
    manifest,
    pinned,
    remotes,
    write_course,
)

__all__ = ["pinned", "remotes"]

ADDS = "{uk: 'Типові <значення>.', en: 'Default <values>.'}"
DEEPENS = f", deepens: {{block: use, adds: {ADDS}}}"
RIGHT_AFTER = "path standard: more deepens use right after it; put another block between them"
NO_QUIZ = "use: more deepens it, but it has no quiz.yaml: nothing recalls it in between"


def path(*blocks: str) -> str:
    return f"\n  - {{id: standard, title: {{uk: S, en: S}}, blocks: [{', '.join(blocks)}]}}"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """The topic of `use` comes back in `more`, with `other` between them."""
    blocks = block("use") + block("other", "use") + block("more", "other", DEEPENS)
    write_course(tmp_path / "demo", manifest("demo", blocks, path("use", "other", "more")))
    return tmp_path / "demo"


def site_of(root: Path) -> Path:
    out = root / "build" / "site"
    _ = course_site.build_site(root, out)
    return out


def test_a_topic_that_comes_back_passes(root: Path) -> None:
    errors, warnings = course_check.check(root)
    assert errors == []
    assert RIGHT_AFTER not in warnings


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("{block: use,", "{block: ghost,", "more: deepens: unknown block ghost"),
        ("{block: use,", "{block: more,", "more: deepens: names itself"),
        ("{block: use,", "{block: 'git:use',", "more: deepens: git:use is not an id of this course"),
        (", en: 'Default <values>.'", "", "more: deepens: use: no adds.en"),
        ("en: 'Default <values>.'", "en: 5", "more: deepens: use: no adds.en"),
        (
            "id: other, kind: lesson, level: 1, requires: [use]",
            "id: other, kind: lesson, level: 1, requires: []",
            "more: deepens: use is not required, directly or through another block",
        ),
    ],
)
def test_a_wrong_round_is_refused(root: Path, old: str, new: str, expected: str) -> None:
    change(root, old, new)
    assert expected in errors_of(root)


@pytest.mark.parametrize("value", ["use", "[use]", "5", "{block: use}", "{block: use, adds: soon}", "null"])
def test_a_round_of_another_form_is_named(root: Path, value: str) -> None:
    change(root, DEEPENS, f", deepens: {value}")
    assert errors_of(root) == ["more: deepens: not an entry with `block` and `adds` (a text per language)"]


def test_a_return_with_nothing_in_between_is_a_warning(root: Path) -> None:
    change(root, "blocks: [use, other, more]", "blocks: [use, more]")
    errors, warnings = course_check.check(root)
    assert errors == []
    assert RIGHT_AFTER in warnings
    found = [one for one in course_agent.findings(root) if one["message"] == RIGHT_AFTER]
    assert [one["code"] for one in found] == ["order"]


def test_an_earlier_round_without_a_quiz_is_a_warning(root: Path) -> None:
    assert NO_QUIZ in course_check.check(root)[1]
    _ = (root / "blocks/use/quiz.yaml").write_text("format: quiz/1\n", encoding="utf-8")
    assert NO_QUIZ not in course_check.check(root)[1]


def test_both_pages_say_what_was_left_out(root: Path) -> None:
    out = site_of(root)
    early = (out / "blocks/use/en.html").read_text(encoding="utf-8")
    assert (
        "<h2>Enough for now</h2>\n<p>You can go on with what you have. Left out on purpose, it comes later:</p>\n"
        '<ul><li><a href="../../blocks/more/en.html">more EN</a>: Default &lt;values&gt;.</li></ul>'
    ) in early
    deep = (out / "blocks/more/en.html").read_text(encoding="utf-8")
    note = (
        '<p>You used this topic in <a href="../../blocks/use/en.html">use EN</a>. New here:'
        " Default &lt;values&gt;.</p>"
    )
    assert deep.index("</h1>") < deep.index(note) < deep.index("Body of more.")
    other = (out / "blocks/other/en.html").read_text(encoding="utf-8")
    assert "Enough for now" not in other
    assert "You used this topic" not in other


def asked(name: str, kind: str = "") -> str:
    """Return a question of a quiz; `open` with the keys of its type."""
    head = f"  - id: {name}\n    prompt: {{uk: '{name}?', en: '{name}?'}}\n"
    if kind == "open":
        points = "{uk: a, en: a}, {uk: b, en: b}"
        return f"{head}    type: open\n    answer: {{uk: x, en: x}}\n    points: [{points}]\n"
    choices = "".join(
        f"      - {{id: {one}, correct: {right}, text: {{uk: {one}, en: {one}}}, why: {{uk: w, en: w}}}}\n"
        for one, right in (("this", "true"), ("that", "false"))
    )
    return f"{head}    choices:\n{choices}"


def quiz_of(root: Path, block_id: str, *questions: str) -> None:
    text = "format: quiz/1\nquestions:\n" + "".join(questions)
    _ = (root / "blocks" / block_id / "quiz.yaml").write_text(text, encoding="utf-8")


def warm_up_of(page: str) -> str:
    start = page.index('<section id="warm-up"')
    return page[start : page.index("</section>", start)]


@pytest.mark.parametrize("lang", ["en", "uk"])
def test_the_later_page_starts_with_questions_of_the_earlier_block(root: Path, lang: str) -> None:
    quiz_of(root, "use", asked("long", "open"), asked("a"), asked("b"), asked("c"), asked("d"))
    page = (site_of(root) / f"blocks/more/{lang}.html").read_text(encoding="utf-8")
    warm = warm_up_of(page)
    assert 'data-quiz="demo/use"' in warm
    assert 'data-pick="3"' in warm
    assert f'<a href="../../blocks/use/{lang}.html">use {lang.upper()}</a>' in warm
    # Without the script the first three that can be checked are in sight; the script may choose others.
    assert re.findall(r'<li data-id="(\w+)" data-rev="1"( hidden)?>', warm) == [
        ("a", ""),
        ("b", ""),
        ("c", ""),
        ("d", " hidden"),
    ]
    assert page.index("</h1>") < page.index('id="warm-up"') < page.index("Body of more.")
    for name in ("course_schedule.js", "course_quiz.js"):
        assert page.count(f'src="../../{name}"') == 1


def test_the_scripts_stand_once_on_a_page_with_both(root: Path) -> None:
    quiz_of(root, "use", asked("a"))
    quiz_of(root, "more", asked("own"))
    page = (site_of(root) / "blocks/more/en.html").read_text(encoding="utf-8")
    assert page.index('id="warm-up"') < page.index('id="quiz"')
    assert page.count('src="../../course_quiz.js"') == 1
    # The warm-up adds no second copy to the questions of the day.
    assert (root / "build/site/due.en.html").read_text(encoding="utf-8").count('data-id="a"') == 1


@pytest.mark.parametrize("questions", [(), (asked("long", "open"),)])
def test_no_warm_up_without_a_question_to_check(root: Path, questions: tuple[str, ...]) -> None:
    if questions:
        quiz_of(root, "use", *questions)
    page = (site_of(root) / "blocks/more/en.html").read_text(encoding="utf-8")
    assert "warm-up" not in page
    assert "course_quiz.js" not in page


def test_the_packs_tell_the_tutor(root: Path) -> None:
    courses = course_map.load_all(root)
    early = course_study.pack_text(root, courses, ("", "use"), "en")
    deep = course_study.pack_text(root, courses, ("", "more"), "en")
    assert early is not None
    assert deep is not None
    line = "Left out on purpose, taught later (name it, do not teach it here)"
    assert f"- {line}:\n  - **more EN**: Default <values>.\n" in early
    assert "- Comes back to **use EN** and adds: Default <values>.\n" in deep


def test_a_course_without_rounds_looks_as_before(root: Path) -> None:
    change(root, DEEPENS, "")
    assert NO_QUIZ not in course_check.check(root)[1]
    page = (site_of(root) / "blocks/use/en.html").read_text(encoding="utf-8")
    assert "Enough for now" not in page
    pack = course_study.pack_text(root, course_map.load_all(root), ("", "more"), "en")
    assert pack is not None
    assert "Comes back to" not in pack


@pytest.mark.parametrize("value", ["5", "{block: what-is-git, adds: soon}", "{block: 'no such', adds: {en: x}}"])
@pytest.mark.usefixtures("pinned")
def test_a_wrong_round_in_a_linked_course_does_not_stop_this_one(tmp_path: Path, remotes: Path, value: str) -> None:
    import course_sources

    shared = remotes / "acme/git-course.git"
    file = shared / "course.yaml"
    text = file.read_text(encoding="utf-8")
    title = "title: {uk: 'first-commit UK'"
    assert title in text
    _ = file.write_text(text.replace(title, f"deepens: {value}, {title}"), encoding="utf-8")
    root = consumer(tmp_path / "demo", commit(shared))
    course_sources.write_lock(root)
    _ = site_of(root)
