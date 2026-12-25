"""The look of the site: the first page, the parts of a block page, the code, and no script inside a page."""

import html
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_check
import course_look
import course_site
from test_course_links import block, manifest, write_course
from test_course_quiz import QUIZ

HEAD = """title: {uk: "Проба", en: "A trial"}
description: {uk: "Два блоки.", en: "Two <small> blocks."}
"""
PATHS = """
  - id: quick
    title: {uk: "Швидко", en: "Quick"}
    blocks: [one]
  - id: full
    title: {uk: "Повністю", en: "In full"}
    blocks: [one, two]
"""
LESSON = """
**New here:** a value has *one* owner.

## 1. Run it

```rust
fn main() { let a = "x < y"; } // end
```

```text
x < y
```

## 2. Your turn

> **Hint.** Look at the type.

## 2. Your turn

**Bold** is not a note.
"""


def build(tmp_path: Path, *, lesson: str = LESSON, head: str = HEAD, paths: str = PATHS) -> Path:
    root = tmp_path / "demo"
    write_course(root, manifest("demo", block("one") + block("two", "one"), paths, head))
    file = root / "blocks" / "one" / "en.md"
    _ = file.write_text(file.read_text("utf-8").replace("Body of one.\n", lesson), "utf-8")
    _ = (root / "blocks" / "one" / "quiz.yaml").write_text(QUIZ, encoding="utf-8")
    _ = course_site.build_site(root, tmp_path / "site")
    return tmp_path / "site"


@pytest.fixture
def out(tmp_path: Path) -> Path:
    return build(tmp_path)


def lesson_of(out: Path, name: str = "one") -> str:
    return (out / "blocks" / name / "en.html").read_text(encoding="utf-8")


def test_the_first_page_says_what_the_course_is_and_offers_one_start(out: Path) -> None:
    page = (out / "index.en.html").read_text(encoding="utf-8")
    assert "<h1>A trial</h1>" in page
    assert '<p class="lead">Two &lt;small&gt; blocks.</p>' in page
    assert re.findall(r'id="go"[^>]*href="([^"]+)"', page) == ["blocks/one/en.html"]
    assert "<h1>Проба</h1>" in (out / "index.uk.html").read_text(encoding="utf-8")


def test_without_a_title_the_name_of_the_course_is_shown(tmp_path: Path) -> None:
    page = (build(tmp_path, head="") / "index.en.html").read_text(encoding="utf-8")
    assert "<h1>Demo</h1>" in page
    assert 'class="lead"' not in page


def test_the_paths_are_radio_buttons_with_the_first_one_chosen(out: Path) -> None:
    page = (out / "index.en.html").read_text(encoding="utf-8")
    assert re.findall(r'name="path" id="path-(\w+)" value="\w+"( checked)?', page) == [
        ("quick", " checked"),
        ("full", ""),
    ]
    full = page[page.index('<section data-path="full">') :]
    assert 'data-block="demo/two"' in full[: full.index("</section>")]
    # The card says what is new in the block, and what it needs.
    assert "<p>A value has one owner.</p>" in page
    assert "You need first: one" in page


def test_a_time_is_shown_for_a_path_only_when_every_block_has_one(tmp_path: Path) -> None:
    root = tmp_path / "demo"
    timed = block("one", more=", minutes: 45")
    write_course(root, manifest("demo", timed + block("two", "one"), PATHS, HEAD))
    _ = course_site.build_site(root, tmp_path / "site")
    page = (tmp_path / "site" / "index.en.html").read_text(encoding="utf-8")
    quick, full = page.split('<section data-path="full">')
    assert "about 45 min" in quick
    assert "about" not in full[: full.index("<ol>")]


@pytest.mark.parametrize(
    ("head", "more", "expected"),
    [
        ("title: Trial\n", "", "title is not a text per language"),
        ("title: {uk: 5, en: Trial}\n", "", "title has no line of text in uk"),
        ('description: {uk: " ", en: x}\n', "", "description has no line of text in uk"),
        ("", ", minutes: 0", "one: minutes is not a whole number above 0: 0"),
        ("", ", minutes: true", "one: minutes is not a whole number above 0: True"),
    ],
)
def test_check_refuses_a_broken_text_of_the_first_page(
    tmp_path: Path, head: str, more: str, expected: str
) -> None:
    write_course(tmp_path, manifest("demo", block("one", more=more)))
    file = tmp_path / "course.yaml"
    _ = file.write_text(manifest("demo", block("one", more=more), head=head), encoding="utf-8")
    assert [error for error in course_check.check(tmp_path)[0] if expected in error]


def test_a_title_in_one_language_is_a_warning_and_the_other_shows_the_name(tmp_path: Path) -> None:
    out = build(tmp_path, head="title: {en: Trial}\n")
    errors, warnings = course_check.check(tmp_path / "demo")
    assert not [error for error in errors if "title" in error]
    assert "course.yaml: title has no uk: the first page does without it" in warnings
    assert "<h1>Trial</h1>" in (out / "index.en.html").read_text(encoding="utf-8")
    assert "<h1>Demo</h1>" in (out / "index.uk.html").read_text(encoding="utf-8")


def test_a_new_course_does_not_call_an_english_title_ukrainian() -> None:
    template = Path(course_site.__file__).parent.parent / "course.yaml.jinja"
    assert "\ntitle: {en: {{ title | tojson }}}\n" in template.read_text(encoding="utf-8")


def test_a_heading_in_a_quote_or_a_list_opens_no_section() -> None:
    body = course_site.render("## One\n\n> ## Quoted\n\n- ## Listed\n\n## Two\n\nText.\n")
    text, entries = course_look.sections(body, "en", set())
    assert [entry.title for entry in entries] == ["One", "Two"]
    first, second = text.split("</section>\n")[:2]
    assert "<h2>Quoted</h2>" in first
    assert first.count("<blockquote>") == first.count("</blockquote>") == 1
    assert first.count("<ul>") == first.count("</ul>") == 1
    assert "<h2>Two</h2>" in second


def test_the_contents_lead_to_every_part_and_no_id_repeats(out: Path) -> None:
    page = lesson_of(out)
    listed = page[page.index('<details class="contents">') :]
    anchors = [
        html.unescape(link)
        for link in re.findall(r'href="#([^"]+)"', listed[: listed.index("</details>")])
    ]
    ids = [html.unescape(name) for name in re.findall(r'\sid="([^"]+)"', page)]
    # The numbered steps, then the rest apart.
    steps, rest = listed[: listed.index("</details>")].split('<ol class="rest">')
    assert steps.count("<li>") == 3
    assert '<li><a href="#quiz">Quiz</a></li>' in rest
    assert anchors[:3] == ["s-1-run-it", "s-2-your-turn", "s-2-your-turn-2"]
    assert set(anchors) <= set(ids)
    assert len(ids) == len(set(ids))


def test_a_part_and_a_note_get_the_look_of_their_first_words(out: Path) -> None:
    page = lesson_of(out)
    assert '<section class="part kind run" id="s-1-run-it">' in page
    assert '<section class="part kind exercise" id="s-2-your-turn">' in page
    assert '<p class="note new">' in page
    assert '<blockquote class="note hint">' in page
    assert "<p><strong>Bold</strong> is not a note.</p>" in page


def test_what_a_block_needs_stands_in_its_map_and_not_in_a_box(out: Path) -> None:
    page = lesson_of(out, "two")
    around = page[page.index('<nav class="around"') :]
    around = around[: around.index("</nav>")]
    needs, opens = around.split('<div class="here">')
    assert '<a href="../../blocks/one/en.html">one EN</a>' in needs
    assert "No further block." in opens
    assert 'class="need"' not in page
    assert "<blockquote" not in page


def test_two_boxes_stand_before_the_first_step_and_a_warning_is_always_one() -> None:
    box = '<p class="note new"><svg>x</svg>N</p>'
    quote = "<blockquote>\n<p>Q</p>\n</blockquote>"
    warning = '<p class="note warning"><svg>x</svg>W</p>'
    plain = '<blockquote class="aside">\n<p>Q</p>\n</blockquote>'
    step = f"<h2>1. Run</h2>{box}{quote}"
    assert course_look.few_boxes(box + box + quote + step, 2) == box + box + plain + step
    assert course_look.few_boxes(box + quote + warning + step, 2) == box + plain + warning + step
    assert course_look.few_boxes(box + box + step, 1) == box + "<p>N</p>" + step


def test_a_check_with_a_number_is_not_a_step() -> None:
    _, entries = course_look.sections("<h2>1. Run it</h2>\n<h2>2. Check yourself</h2>\n", "en", set())
    assert [(entry.title, entry.step) for entry in entries] == [("1. Run it", True), ("Check yourself", False)]


def test_the_lessons_come_before_the_search_on_the_first_page(out: Path) -> None:
    page = (out / "index.en.html").read_text(encoding="utf-8")
    order = [page.index(text) for text in ('id="go"', 'class="paths"', 'id="today"', 'id="search"')]
    assert order == sorted(order)


def test_code_has_colours_and_a_copy_button_and_output_only_a_label(out: Path) -> None:
    page = lesson_of(out)
    frames = re.findall(r'<div class="code">.*?</pre></div>', page, re.DOTALL)
    assert len(frames) == 2
    assert '<span class="k">fn</span>' in frames[0]
    assert '<ui-copy data-target="#code-1">' in frames[0]
    # A button with a name of its own hides what is said inside it.
    button = frames[0][frames[0].index("<button") : frames[0].index("</button>")]
    assert "status" not in button
    assert '<span role="status"><span data-when="copied">Copied.</span>' in frames[0]
    assert "ui-copy" not in frames[1]
    assert "<span>Output</span>" in frames[1]


@pytest.mark.parametrize("language", ["rust", "python", "bash", "toml", "no-such-language"])
def test_the_colours_do_not_change_the_code(language: str) -> None:
    code = "\n  let a = \"<b>&amp;\"; # it's\r\n\tx\n\n"
    shown = course_look.highlighted(code, language)
    assert course_look.TAG.sub("", shown) == html.escape(code)


def test_a_block_page_leads_on_along_each_path(out: Path) -> None:
    page = lesson_of(out)
    # The quick path ends here; the full one goes on, and is seen without a script.
    assert '<nav class="pager" data-path="full" aria-label="In full"><div class="next">' in page
    assert re.findall(r'<div class="next">.*?href="([^"]+)"', page) == ["../../blocks/two/en.html"]
    assert '<div class="previous">' not in page
    assert '<div class="previous">' in lesson_of(out, "two")


def test_no_page_holds_a_script_or_a_style_of_its_own(out: Path) -> None:
    """A host with a strict content policy runs only the files of the site."""
    pages = sorted(out.rglob("*.html"))
    assert pages
    for page in pages:
        text = page.read_text(encoding="utf-8")
        assert not re.findall(r"<script(?![^>]*\ssrc=)[^>]*>", text), page
        tags = " ".join(re.findall(r"<[a-z][^>]*>", text))
        assert not re.findall(r'\son[a-z]+="|\sstyle="|<style|javascript:', tags), page


def test_what_the_browser_keeps_for_a_course_carries_its_name(out: Path) -> None:
    """Several courses may share one address."""
    assert '<body data-course="demo">' in lesson_of(out)
    for name in ("course.js", "course_quiz.js"):
        assert "${document.body.dataset.course}/" in (out / name).read_text(encoding="utf-8")
