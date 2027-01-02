"""What a learner meets on the built pages: links to hints, closed answers, code words, the width of a phone.

The width and the title are measured in a browser by `scripts/browser_check.py`; the gate has none, so the tests here
only hold the rules of the style sheet that make them work.
"""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_look
import course_site
from test_course_links import block, change, manifest, write_course

TOOLS = Path(__file__).parent.parent / "template" / "tools"
PATHS = "\n  - {id: standard, title: {uk: S, en: S}, blocks: [one, two]}"
LESSON = """
## 1. Predict

What does it print?

<details>
<summary>The `answer`</summary>

It prints **two** lines:

```text
<details>
```

</details>

## Hints

This part of the lesson has the name of a study part. The [hints](hints.{lang}.md) and the
[self-check](self-check.{lang}.md) are below; `<details>` in a sentence stays code.
"""
WHY = "{uk: 'Навіщо `add` тут.', en: 'Why `add` is here.'}"
MATERIAL = f"{{url: 'https://example.org/a', title: A, kind: read, need: optional, lang: en, why: {WHY}, checked: '2026-12-26'}}"


@pytest.fixture
def out(tmp_path: Path) -> Path:
    """The site of a course whose first block has a closed answer, hints, a self-check and a material."""
    root = tmp_path / "demo"
    marks = f", importance: optional, needed_by: [{{block: two, when: {WHY}}}]"
    write_course(root, manifest("demo", block("one") + block("two", "one") + block("extra", "one", marks), PATHS))
    change(root, "id: one,", f"id: one, materials: [{MATERIAL}],")
    for lang in ("uk", "en"):
        folder = root / "blocks" / "one"
        text = folder / f"{lang}.md"
        _ = text.write_text(text.read_text("utf-8") + LESSON.format(lang=lang), "utf-8")
        _ = (folder / f"hints.{lang}.md").write_text("# H\n\n## Exercise 1\n\n### Hint 1\n\nLook.\n\n### Hint 2\n\nAdd.\n", "utf-8")
        _ = (folder / f"self-check.{lang}.md").write_text("# S\n\n## Why?\n\nThink.\n\n### Answer\n\nSo.\n", "utf-8")
        second = root / "blocks" / "two" / f"{lang}.md"
        _ = second.write_text(second.read_text("utf-8") + f"\nSee the [hints](../one/hints.{lang}.md).\n", "utf-8")
    code = root / "blocks" / "one" / "code"
    (code / "src").mkdir(parents=True)
    (code / "tests").mkdir()
    _ = (code / "Cargo.toml").write_text('[package]\nname = "one"\n', "utf-8")
    _ = (code / "src" / "lib.rs").write_text("/// Exercise 1. Add.\npub fn add() {\n    todo!()\n}\n", "utf-8")
    _ = (code / "tests" / "exercises.rs").write_text("#[test]\nfn exercise_1_add() {}\n", "utf-8")
    _ = course_site.build_site(root, tmp_path / "site")
    return tmp_path / "site"


def page(out: Path, name: str, lang: str) -> str:
    return (out / "blocks" / name / f"{lang}.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("lang", ["uk", "en"])
def test_a_link_to_hints_or_a_self_check_leads_to_them(out: Path, lang: str) -> None:
    text = page(out, "one", lang)
    assert not re.findall(r'href="[^"]*(?:hints|self-check)\.[^"]*"', text)
    lesson = text[text.index("</summary>") :]
    for words, inside in (("hints", "Look."), ("self-check", "Think.")):
        target = re.search(rf'<a href="#([^"]+)">{words}</a>', lesson)
        assert target, words
        section = text[text.index(f'id="{target[1]}"') :]
        assert inside in section[: section.index("</section>")]
    # Another block's hints are on that block's page.
    assert f'<a href="../one/{lang}.html">hints</a>' in page(out, "two", lang)


@pytest.mark.parametrize("lang", ["uk", "en"])
def test_an_answer_in_a_text_is_closed_until_asked(out: Path, lang: str) -> None:
    text = page(out, "one", lang)
    answer = re.search(r"<details><summary>The <code>answer</code></summary>(.*?)</details>", text, re.DOTALL)
    assert answer
    assert "It prints <strong>two</strong> lines" in answer[1]
    assert "<p>&lt;details" not in text
    assert "<p>&lt;/details" not in text
    assert "<code>&lt;details&gt;</code> in a sentence stays code" in text


def test_no_other_html_of_a_text_becomes_a_tag() -> None:
    text = "<details open onclick='x()'>\n<summary>A</summary>\n\nB\n\n</details>\n\n<script>x()</script>\n"
    shown = course_site.render(text)
    assert "<details" not in shown
    assert "<script" not in shown
    assert course_site.render("<details><summary><img src=x></summary>\n\nB\n\n</details>\n").count("<img") == 0


def test_no_page_shows_backticks(out: Path) -> None:
    """The reasons of materials and optional blocks, the way to check an exercise, the versions."""
    for file in sorted(out.rglob("*.html")):
        text = re.sub(r"<(pre|script|textarea)\b.*?</\1>", "", file.read_text(encoding="utf-8"), flags=re.DOTALL)
        shown = re.sub(r"<[^>]*>", "", text)
        assert not re.findall(r"`[^`]+`", shown), file
    assert "Why <code>add</code> is here." in page(out, "one", "en")
    assert "<code>course.py serve</code>" in page(out, "one", "en")
    assert "Why <code>add</code> is here." in (out / "tree.en.html").read_text(encoding="utf-8")


def test_only_what_follows_something_to_run_is_called_output() -> None:
    def labels(text: str, lang: str = "en") -> list[str]:
        shown = course_look.framed_code(course_site.render(text), lang)
        return re.findall(r'<div class="code-bar"><span>([^<]*)</span>', shown)

    run, drawing = "```bash\nls\n```\n", "```text\nbox --> box\n```\n"
    assert labels(run + "\nIt prints:\n\n" + drawing) == ["Bash", "Output"]
    assert labels(drawing) == ["Text"]
    assert labels(drawing, "uk") == ["Текст"]
    assert labels(run + "\n## The parts\n\n" + drawing) == ["Bash", "Text"]
    assert labels(run + drawing + "\nThe parts:\n\n" + drawing) == ["Bash", "Output", "Text"]
    assert labels("```yaml\na: 1\n```\n" + drawing) == ["YAML", "Text"]
    assert labels(drawing.replace("text", "output")) == ["Output"]


def rule(name: str) -> str:
    """Return every declaration that the style sheet gives a selector."""
    text = (TOOLS / "course.css").read_text(encoding="utf-8")
    return " ".join(re.findall(rf"(?m)^\s*{re.escape(name)} \{{([^}}]*)\}}", text))


def test_a_long_title_wraps_in_the_bar_and_in_the_links_to_the_next_block() -> None:
    home = rule(".home")
    assert home
    assert not re.findall(r"nowrap|ellipsis|hidden", home)
    assert "flex: none" in rule("header .ui-lang")
    for name in (".home", ".pager > div"):
        assert "min-width: 0" in rule(name), name
        assert "overflow-wrap: anywhere" in rule(name), name
