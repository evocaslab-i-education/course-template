#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "markdown-it-py>=3.0.0", "playwright>=1.55", "pygments>=2.19.0", "pytest>=8", "pyyaml>=6.0.2",
# ]
# ///
"""Drive the quiz and the answer log in a real browser: keyboard only, scripts off, light and dark,
320 px, export and import, a storage that fails.

Usage: scripts/browser_check.py WORK_DIR [--browser PATH]

It builds a demo course in WORK_DIR, serves it on 127.0.0.1 and writes screenshots next to it.
Needs a Chromium: `uv run --with playwright playwright install chromium`, or name one with --browser.
"""

import argparse
import json
import re
import shutil
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import (
    Browser,
    ConsoleMessage,
    Locator,
    Page,
    Route,
    expect,
    sync_playwright,
)

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "template" / "tools"), str(ROOT / "tests")]

import course_serve  # noqa: E402
import course_site  # noqa: E402
import course_tutor  # noqa: E402
from test_course_kinds import KINDS
from test_course_links import block, manifest, write_course  # noqa: E402
from test_course_quiz import QUIZ  # noqa: E402
from test_course_serve import Model, reply, started  # noqa: E402

# A second question with two correct answers and a long line of code.
SECOND = """  - id: two-right
    prompt: {en: "Which hold?", uk: "Що з цього правда?"}
    code: |
      let a_very_long_name_of_a_variable = String::from("a text that does not fit a narrow screen");
    choices:
      - id: a
        correct: true
        text: {en: "First", uk: "Перше"}
        why: {en: "First holds.", uk: "Перше так."}
      - id: b
        correct: true
        text: {en: "Second", uk: "Друге"}
        why: {en: "Second holds.", uk: "Друге так."}
      - id: c
        text: {en: "Third_without_any_space_in_it_so_it_must_wrap_somewhere", uk: "Третє"}
        why: {en: "Third does not.", uk: "Третє ні."}
"""


LANGUAGES = ("uk", "en", "ru")


def with_russian(text: str) -> str:
    """Give each text of a course file a Russian one: the Ukrainian words again, only the length matters."""
    text = text.replace("languages: [uk, en]", "languages: [uk, en, ru]")
    return re.sub(r"""\buk: ("[^"]*"|'[^']*'|[^,}\n"']+)""", r"uk: \1, ru: \1", text)


def build(work: Path) -> Path:
    """Write the demo course in three languages and its site."""
    course = work / "course"
    shutil.rmtree(course, ignore_errors=True)
    write_course(course, with_russian(manifest("demo", block("one") + block("two", "one"))))
    for lang in LANGUAGES:
        file = course / "blocks" / "one" / f"{lang}.md"
        _ = file.write_text(file.read_text("utf-8") + "\n## Part\n\nText.\n", "utf-8")
    _ = (course / "blocks" / "one" / "quiz.yaml").write_text(with_russian(QUIZ + SECOND), "utf-8")
    _ = (course / "blocks" / "two" / "quiz.yaml").write_text(
        with_russian("format: quiz/1\nshuffle: false\nquestions:\n" + KINDS), "utf-8"
    )
    out = work / "site"
    _ = course_site.build_site(course, out)
    return out


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass


def build_rounds(work: Path) -> Path:
    """Write a course whose second block deepens the first, and its site."""
    course = work / "rounds"
    shutil.rmtree(course, ignore_errors=True)
    later = ", deepens: {block: one, adds: {uk: 'Більше.', en: 'More.'}}"
    write_course(course, manifest("demo", block("one") + block("two", "one", later)))
    for lang in ("uk", "en"):
        file = course / "blocks" / "one" / f"{lang}.md"
        _ = file.write_text(file.read_text("utf-8") + "\n## Part\n\nText.\n", "utf-8")
    _ = (course / "blocks" / "one" / "quiz.yaml").write_text(QUIZ + SECOND, "utf-8")
    _ = (course / "blocks" / "two" / "quiz.yaml").write_text(QUIZ, "utf-8")
    out = work / "site-rounds"
    _ = course_site.build_site(course, out)
    return out


def warm_up(browser: Browser, work: Path, errors: list[str]) -> None:
    """The warm-up of a later block: by keyboard, beside its own quiz; 320 px; without scripts."""
    base = serve(build_rounds(work))
    context = browser.new_context(viewport={"width": 320, "height": 800})
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/blocks/two/en.html")
    warm = page.locator("#warm-up")
    expect(warm.locator(".questions")).to_be_hidden()
    expect(page.locator(".run")).to_have_count(2)
    expect(warm.locator(".run legend")).to_have_text("Question 1 of 2")
    warm.locator(".run legend").focus()
    # A wrong answer comes again, so the run may be longer than the two.
    while warm.locator(".run legend").count():
        answer_by_keyboard(page, "#warm-up .run")
        expect(warm.locator(".run .result")).to_be_focused()
        warm.locator(".run > button:not([hidden]):not([type=submit])").focus()
        page.keyboard.press("Enter")
    expect(warm.locator(".run p").first).to_contain_text("of 2")
    expect(page.locator("#quiz .run legend")).to_have_text("Question 1 of 1")
    events = json.loads(page.evaluate(STORED))["events"]
    asked = {event["q"] for event in events if event["type"] == "answer"}
    assert asked == {"demo/one#string-move", "demo/one#two-right"}, asked
    assert overflow(page) <= 0, f"warm-up: sideways {overflow(page)}px"
    _ = page.screenshot(path=work / "warm-up-320.png", full_page=True)
    # The same questions on their own page know the answers.
    ids = page.evaluate("[...document.querySelectorAll('[id]')].map((node) => node.id)")
    assert len(ids) == len(set(ids)), f"an id stands twice: {ids}"
    context.close()

    context = browser.new_context(java_script_enabled=False)
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/blocks/two/uk.html")
    expect(page.locator("#warm-up .questions > li:visible")).to_have_count(2)
    expect(page.locator("#warm-up h2")).to_have_text("Розминка")
    expect(page.locator(".run")).to_have_count(0)
    context.close()


THIRD = """  - id: third
    prompt: {en: "And this?", uk: "А це?"}
    choices:
      - id: sure
        correct: true
        text: {en: "Yes", uk: "Так"}
        why: {en: "It is so.", uk: "Це так."}
      - id: never
        text: {en: "No", uk: "Ні"}
        why: {en: "It is not.", uk: "Це не так."}
"""
RIGHT = ("moved", "a", "b", "sure")


def build_known(work: Path) -> Path:
    """Write a course with a quiz of three questions, and its site."""
    course = work / "known"
    shutil.rmtree(course, ignore_errors=True)
    write_course(course, manifest("demo", block("one")))
    for lang in ("uk", "en"):
        file = course / "blocks" / "one" / f"{lang}.md"
        _ = file.write_text(file.read_text("utf-8") + "\n## Part\n\nText.\n", "utf-8")
    _ = (course / "blocks" / "one" / "quiz.yaml").write_text(QUIZ + SECOND + THIRD, "utf-8")
    out = work / "site-known"
    _ = course_site.build_site(course, out)
    return out


def take_quiz(page: Page, *, right: bool) -> None:
    """Answer a whole run of the quiz; with `right` false every try is wrong."""
    while page.locator(".run legend").count():
        values = page.locator(".run input").evaluate_all("nodes => nodes.map((node) => node.value)")
        good = [value for value in values if value in RIGHT]
        for value in good if right else [one for one in values if one not in RIGHT][:1]:
            page.locator(f".run input[value='{value}']").check()
        press(page, page.locator(".run button[type=submit]"))
        press(page, page.locator(".run > button:not([hidden]):not([type=submit])"))


def known(browser: Browser, work: Path, errors: list[str]) -> None:
    """"I know this" by keyboard, and the weakest blocks in the progress box; 320 px; without scripts."""
    base = serve(build_known(work))
    context = browser.new_context(viewport={"width": 320, "height": 800})
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/blocks/one/en.html")
    button = page.get_by_role("button", name="Go to the quiz")
    weak = page.locator("#progress .weak")
    expect(button).to_be_visible()
    expect(weak).to_be_empty()
    press(page, button)
    expect(page.locator(".run legend")).to_be_focused()
    expect(page.locator(".run > p").first).to_have_text("Every answer right at the first try marks this block done.")
    take_quiz(page, right=False)
    expect(page.locator(".run .verdict")).to_contain_text("Nothing was marked")
    expect(page.locator("#mark-done input")).not_to_be_checked()
    expect(button).to_be_visible()
    page.locator("#progress summary").click()
    expect(weak).to_contain_text("Your weakest blocks")
    expect(weak.locator("li")).to_have_text("one EN: not right the last time: 3 of 3")
    expect(weak.locator("a")).to_have_attribute("href", "../../blocks/one/en.html")
    assert overflow(page) <= 0, f"know: sideways {overflow(page)}px"
    _ = page.screenshot(path=work / "weakest-320.png", full_page=True)

    press(page, button)
    take_quiz(page, right=True)
    expect(page.locator(".run .verdict")).to_contain_text("now marked done")
    expect(page.locator("#mark-done input")).to_be_checked()
    expect(page.locator("#know")).to_be_hidden()
    events = json.loads(page.evaluate(STORED))["events"]
    marked = [event for event in events if event["type"] == "block"]
    assert [(event["block"], event["done"]) for event in marked] == [("demo/one", True)], marked
    # The box takes the mark back, and the offer returns.
    page.locator("#mark-done input").uncheck()
    expect(button).to_be_visible()
    # A run that was not asked for as a test marks nothing.
    press(page, page.get_by_role("button", name="Start again"))
    take_quiz(page, right=True)
    expect(page.locator(".run .verdict")).to_have_count(0)
    expect(page.locator("#mark-done input")).not_to_be_checked()
    _ = page.goto(f"{base}/index.en.html")
    page.locator("#progress summary").click()
    expect(page.locator("#progress .weak a")).to_have_attribute("href", "blocks/one/en.html")
    context.close()

    context = browser.new_context(java_script_enabled=False)
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/blocks/one/uk.html")
    expect(page.locator("#know")).to_be_hidden()
    context.close()


def build_explainer(work: Path) -> Path:
    """Write a course with the ownership explainer, and its site."""
    course = work / "explained"
    shutil.rmtree(course, ignore_errors=True)
    write_course(course, manifest("demo", block("ownership")))
    example = ROOT / "tests" / "examples" / "ownership" / "explainer.yaml"
    _ = shutil.copyfile(example, course / "blocks" / "ownership" / "explainer.yaml")
    out = work / "site-explained"
    _ = course_site.build_site(course, out)
    return out


def tab_to(page: Page, selector: str, key: str = "Enter") -> None:
    """Reach a control with the Tab key alone and press it."""
    for _ in range(60):
        if page.evaluate("s => document.activeElement.matches(s)", selector):
            page.keyboard.press(key)
            return
        page.keyboard.press("Tab")
    message = f"the Tab key does not reach {selector}"
    raise AssertionError(message)


def explainer(browser: Browser, work: Path, errors: list[str]) -> None:
    """The explainer by keyboard only, at 320 px in dark, and without scripts."""
    base = serve(build_explainer(work))
    context = browser.new_context(viewport={"width": 320, "height": 800}, color_scheme="dark")
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/blocks/ownership/en.html")
    shown = page.locator("#steps figure:visible")
    status = page.locator("#steps > [role=status]")
    expect(shown).to_have_count(1)
    expect(shown.locator("figcaption")).to_contain_text("Step 1 of 3")
    expect(status).to_have_text("")
    tab_to(page, "#steps .next")
    # The question comes before the state.
    expect(page.locator("#steps legend").last).to_have_text("What happens now?")
    expect(shown.locator(".boxes")).to_be_hidden()
    expect(shown.locator("pre.code")).to_be_visible()
    expect(page.locator("#steps .next")).to_be_focused()
    expect(status).to_have_text("Step 2 of 3. What happens now?")
    tab_to(page, "#steps form button")
    expect(page.locator("#steps form [role=status]")).to_have_text("Choose an answer first.")
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Space")
    tab_to(page, "#steps form button")
    expect(page.locator("#steps .verdict")).to_be_focused()
    expect(shown.locator(".boxes")).to_be_visible()
    expect(status).to_contain_text("a moved: may not be used")
    _ = page.screenshot(path=work / "explainer-320-dark.png", full_page=True)
    tab_to(page, "#steps .next")
    expect(shown.locator(".error")).to_be_visible()
    expect(status).to_contain_text("error[E0382]")
    expect(page.locator("#steps .next")).to_have_attribute("aria-disabled", "true")
    expect(page.locator("#steps .next")).to_be_focused()
    # The slider by its arrow keys; an answered question is not asked again.
    page.locator("#steps input[type=range]").focus()
    page.keyboard.press("ArrowLeft")
    expect(shown.locator("figcaption")).to_contain_text("Step 2 of 3")
    expect(page.locator("#steps form")).to_have_count(0)
    page.keyboard.press("Home")
    expect(shown.locator("figcaption")).to_contain_text("Step 1 of 3")
    # Another case starts at its first step.
    page.locator("#steps .cases input").first.focus()
    page.keyboard.press("ArrowDown")
    expect(shown.locator("pre.code")).to_contain_text("let b = &a;")
    expect(shown.locator("figcaption")).to_contain_text("Step 1 of 3")
    assert overflow(page) <= 0, f"explainer: sideways {overflow(page)}px"
    context.close()

    context = browser.new_context(java_script_enabled=False, viewport={"width": 320, "height": 800})
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/blocks/ownership/uk.html")
    expect(page.locator("#steps figure:visible")).to_have_count(9)
    expect(page.locator("#steps .predict:visible")).to_have_count(0)
    expect(page.locator("#steps h3:visible")).to_have_count(3)
    assert overflow(page) <= 0, f"explainer without scripts: sideways {overflow(page)}px"
    _ = page.screenshot(path=work / "explainer-320-no-script.png", full_page=True)
    context.close()


def serve(folder: Path) -> str:
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}"


def watched(page: Page, errors: list[str]) -> Page:
    page.on("pageerror", lambda error: errors.append(str(error)))

    def note(message: ConsoleMessage) -> None:
        # The site has no icon of its own: the browser asks for one anyway.
        url = str(message.location.get("url", ""))
        if message.type == "error" and not url.endswith("/favicon.ico"):
            errors.append(f"{message.text} {url}")

    page.on("console", note)
    return page


def overflow(page: Page) -> int:
    return page.evaluate(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )


def answer_by_keyboard(page: Page, run: str = ".run") -> None:
    """Answer the question on screen with the keyboard only; focus starts in the quiz."""
    page.keyboard.press("Tab")
    while not page.evaluate("run => document.activeElement.matches(`${run} input`)", run):
        page.keyboard.press("Tab")
    page.keyboard.press("Space")
    button = page.locator(f"{run} button[type=submit]")
    while not button.evaluate("node => node === document.activeElement"):
        page.keyboard.press("Tab")
    page.keyboard.press("Enter")


def keyboard_run(browser: Browser, base: str, work: Path, errors: list[str]) -> None:
    page = watched(browser.new_page(), errors)
    _ = page.goto(f"{base}/blocks/one/en.html")
    expect(page.locator(".questions")).to_be_hidden()
    page.locator(".run legend").focus()
    number = 0
    while page.locator(".run legend").count():
        number += 1
        expect(page.locator(".run legend")).to_have_text(
            re.compile(f"^Question {number} of [234]$")
        )
        answer_by_keyboard(page)
        result = page.locator(".run .result")
        expect(result).to_have_text(re.compile("^(Correct|Not correct)$"))
        expect(result).to_be_focused()
        first = page.locator(".run .answers li").first
        expect(first).to_contain_text("Your answer")
        page.keyboard.press("Tab")
        while not page.evaluate("document.activeElement.matches('.run button:not([hidden])')"):
            page.keyboard.press("Tab")
        page.keyboard.press("Enter")
    expect(page.locator(".run p").first).to_contain_text("Right: ")
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    expect(page.locator(".run legend")).to_have_text("Question 1 of 2")
    page.close()


STORED = "localStorage.getItem('course-progress/2')"
EVIL = (
    '{"format":"course-progress/2","events":[{"id":"e","at":"2026-12-24T00:00:00Z",'
    '"day":"2026-12-24","type":"answer","q":"x","rev":1,"result":"<img src=x onerror=alert(1)>"}]}'
)


def download(page: Page) -> bytes:
    """Export by keyboard and return the file."""
    page.locator("#progress summary").focus()
    if page.locator("#progress details").get_attribute("open") is None:
        page.keyboard.press("Enter")
    page.keyboard.press("Tab")
    expect(page.locator("#progress .export")).to_be_focused()
    with page.expect_download() as waited:
        page.keyboard.press("Enter")
    assert re.fullmatch(r"course-progress-\d{4}-\d\d-\d\d\.json", waited.value.suggested_filename)
    return Path(waited.value.path()).read_bytes()


def choose(page: Page, file: Path) -> None:
    """Choose a file to import, from the keyboard: Enter on the file field opens the chooser."""
    field = page.locator("#progress input[type=file]")
    field.focus()
    expect(field).to_be_focused()
    with page.expect_file_chooser() as waited:
        page.keyboard.press("Enter")
    waited.value.set_files(file)


def answer_log(browser: Browser, base: str, work: Path, errors: list[str]) -> None:
    first = browser.new_context(accept_downloads=True)
    page = watched(first.new_page(), errors)
    _ = page.goto(f"{base}/blocks/one/en.html")
    answered = 0
    while page.locator(".run legend").count():
        answered += 1
        page.locator(".run input").first.check()
        page.locator(".run button[type=submit]").click()
        page.locator(".run > button:not([hidden]):not([type=submit])").click()
    offered = page.locator(".run .ui-chip").last
    expect(offered).to_have_text("Export to a file")
    offered.focus()
    with page.expect_download():
        page.keyboard.press("Enter")
    expect(page.locator(".run button")).to_be_focused()
    page.locator("#mark-done input").check()
    exported = download(page)
    events = json.loads(exported)["events"]
    assert sorted(event["type"] for event in events) == ["answer"] * answered + ["block"]
    expect(page.locator("#progress .offer p")).to_have_count(0)
    saved = work / "exported.json"
    _ = saved.write_bytes(exported)
    first.close()

    second = browser.new_context(accept_downloads=True)
    page = watched(second.new_page(), errors)
    page.on("dialog", lambda dialog: dialog.accept())
    _ = page.goto(f"{base}/blocks/one/en.html")
    status = page.locator("#progress [role=status]:not(.live)")
    page.locator("#progress summary").click()
    expect(page.locator("#mark-done input")).not_to_be_checked()
    choose(page, saved)
    expect(status).to_have_text(f"Imported. New entries: {answered + 1}.")
    expect(page.locator("#mark-done input")).to_be_checked()
    stored = page.evaluate(STORED)
    assert download(page) == exported, "the export differs from the imported file"
    choose(page, saved)
    expect(status).to_have_text("Imported. New entries: 0.")
    assert page.evaluate(STORED) == stored
    assert download(page) == exported, "the second import changed the bytes"

    bad = work / "bad.json"
    _ = bad.write_text(EVIL, "utf-8")
    choose(page, bad)
    expect(status).to_contain_text("Nothing was changed")
    assert page.evaluate(STORED) == stored
    assert page.locator("img").count() == 0

    _ = page.goto(f"{base}/tree.en.html")
    expect(page.locator("li[data-state=done]")).to_have_count(1)
    page.locator("#reset").click()
    expect(page.locator("li[data-state=done]")).to_have_count(0)
    expect(page.locator("#progress [role=status]:not(.live)")).to_contain_text("Cleared")
    assert page.evaluate(STORED) is None
    second.close()


def old_marks(browser: Browser, base: str, errors: list[str]) -> None:
    context = browser.new_context()
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/index.en.html")
    page.evaluate("""localStorage.setItem('course-progress/1', '{"demo/one":"done"}')""")
    _ = page.goto(f"{base}/tree.en.html")
    expect(page.locator("li[data-block='demo/one']")).to_have_attribute("data-state", "done")
    expect(page.locator("li[data-block='demo/two']")).to_have_attribute("data-state", "available")
    _ = page.goto(f"{base}/blocks/one/en.html")
    page.locator("#mark-done input").uncheck()
    _ = page.reload()
    expect(page.locator("#mark-done input")).not_to_be_checked()
    context.close()


def warnings(browser: Browser, base: str, work: Path, errors: list[str]) -> None:
    """A storage that refuses every write, and a Safari."""
    context = browser.new_context(accept_downloads=True, viewport={"width": 320, "height": 800})
    context.add_init_script(
        "Storage.prototype.setItem = () => { throw new Error('QuotaExceededError'); };"
        "Object.defineProperty(navigator, 'vendor', { get: () => 'Apple Computer, Inc.' });"
    )
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/blocks/one/en.html")
    expect(page.locator("#progress .safari")).to_be_visible()
    page.locator(".run input").first.check()
    page.locator(".run button[type=submit]").click()
    expect(page.locator("#progress [role=alert]")).to_contain_text("Not saved, export now")
    assert len(json.loads(download(page))["events"]) == 1
    assert overflow(page) <= 0, f"warnings: sideways {overflow(page)}px"
    _ = page.screenshot(path=work / "warnings-320.png", full_page=True)
    context.close()


def without_scripts(browser: Browser, base: str, errors: list[str]) -> None:
    context = browser.new_context(java_script_enabled=False)
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/blocks/one/en.html")
    expect(page.locator(".questions > li")).to_have_count(2)
    expect(page.locator(".run")).to_have_count(0)
    expect(page.locator("#progress")).to_be_hidden()
    why = page.get_by_text("The value is moved.")
    expect(why).to_be_hidden()
    summary = page.locator(".questions summary").first
    summary.focus()
    page.keyboard.press("Enter")
    expect(why).to_be_visible()
    context.close()


def build_paths(work: Path) -> Path:
    """Write a course with two paths and a title, and its site."""
    course = work / "paths"
    shutil.rmtree(course, ignore_errors=True)
    paths = (
        "\n  - id: quick\n    title: {uk: Швидко, en: Quick}\n    blocks: [one]"
        "\n  - id: full\n    title: {uk: Повністю, en: In full}\n    blocks: [one, two]"
    )
    head = "title: {uk: Проба, en: A trial}\ndescription: {uk: Два блоки., en: Two blocks.}\n"
    write_course(course, manifest("demo", block("one") + block("two", "one"), paths, head))
    file = course / "blocks" / "one" / "en.md"
    more = "\n## Run it\n\n```bash\necho 1\n```\n\n## Check yourself\n\nText.\n"
    _ = file.write_text(file.read_text("utf-8") + more, "utf-8")
    _ = (course / "blocks" / "one" / "quiz.yaml").write_text(QUIZ, "utf-8")
    out = work / "paths-site"
    _ = course_site.build_site(course, out)
    return out


def first_page(browser: Browser, work: Path, errors: list[str]) -> None:
    """The paths, the next block, the search by keyboard, the copy button; without scripts too."""
    base = serve(build_paths(work))
    context = browser.new_context(
        viewport={"width": 320, "height": 800}, permissions=["clipboard-read", "clipboard-write"]
    )
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/index.en.html")
    go = page.locator("#go")
    expect(go).to_have_text("Start")
    expect(page.locator('[data-path="full"]')).to_be_hidden()
    # Nothing is due and nothing is weak: no card about it. The links of the header are in the menu.
    expect(page.locator("#search")).to_be_visible()
    expect(page.locator("#today")).to_be_hidden()
    press(page, page.get_by_role("button", name="Menu"))
    expect(page.locator("#menu").get_by_role("link", name="Technology tree")).to_be_visible()
    expect(page.locator("#menu").get_by_role("link", name="Due today")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#menu")).to_be_hidden()
    page.locator("#path-quick").focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator('[data-path="full"]')).to_be_visible()
    expect(page.locator('[data-path="quick"]')).to_be_hidden()
    assert overflow(page) <= 0, f"first page: sideways {overflow(page)}px"

    go.click()
    page.locator("#mark-done input").check()
    page.locator(".code ui-copy button").click()
    expect(page.locator('.code [data-when="copied"]')).to_be_visible()
    assert page.evaluate("navigator.clipboard.readText()").strip() == "echo 1"
    # The chosen path decides what comes next, and is still chosen on the first page.
    expect(page.locator(".pager .next a:visible")).to_have_count(1)
    _ = page.goto(f"{base}/index.en.html")
    expect(page.locator("#path-full")).to_be_checked()
    expect(go).to_have_text("Continue: two EN")
    expect(page.locator("#done-of")).to_have_text("1 of 2 done")
    expect(page.locator('[data-path="full"] [data-block="demo/one"] .state')).to_have_text("Done")

    page.locator("#query").fill("two")
    page.keyboard.press("ArrowDown")
    expect(page.locator("#search li a").first).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator("#query")).to_be_focused()
    context.close()

    context = browser.new_context(java_script_enabled=False)
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/index.en.html")
    page.locator('label[for="path-full"]').click()
    page.set_viewport_size({"width": 320, "height": 800})
    page.get_by_role("button", name="Menu").click()
    expect(page.locator("#menu").get_by_role("link", name="Technology tree")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator('[data-path="full"]')).to_be_visible()
    expect(page.locator("#search")).to_be_hidden()
    expect(page.locator("#today")).to_be_hidden()
    context.close()


def build_tree(work: Path, name: str, version: int) -> str:
    """Serve a course of five blocks whose first one is at `version`."""
    course = work / name
    shutil.rmtree(course, ignore_errors=True)
    entries = ", ".join(
        f"{{version: {n}, date: 2099-01-0{n}, kind: added, text: {{uk: 'Нове {n}.', en: 'New {n}.'}}}}"
        for n in range(2, version + 1)
    )
    blocks = (
        block("one", more=f", version: {version}, minutes: 45, changes: [{entries}]")
        + block("two", "one")
        + block("three", "one")
        + block("four", "two, three")
        + block("five", "four")
    )
    write_course(course, manifest("demo", blocks))
    out = work / f"{name}-site"
    _ = course_site.build_site(course, out)
    return serve(out)


def way(browser: Browser, work: Path, errors: list[str]) -> None:
    """Choose a block in the tree by mouse and by keyboard; its missing blocks come in order."""
    base = build_tree(work, "way", 1)
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/tree.en.html")
    panel = page.locator("#panel")
    expect(panel).to_be_hidden()
    page.locator('.box[data-block="demo/four"]').click()
    expect(panel).to_be_focused()
    expect(panel.locator("h2")).to_have_text("four EN")
    expect(panel.locator(".way-list li")).to_have_text(["one EN", "two EN", "three EN"])
    expect(panel.locator(".panel-after")).to_contain_text("five EN")
    expect(page.locator('.box[data-block="demo/three"] .mark')).to_have_text("3")
    expect(page.locator('.box[data-block="demo/five"]')).to_have_attribute("data-role", "after")
    page.keyboard.press("Escape")
    expect(panel).to_be_hidden()
    expect(page.locator('.box[data-block="demo/three"] .mark')).to_have_text("◇")
    # A mark in the list changes the way.
    page.locator("#block-one input").check()
    button = page.locator("#block-four .way")
    press(page, button)
    expect(panel).to_be_focused()
    expect(panel.locator(".way-list li")).to_have_text(["two EN", "three EN"])
    expect(page.locator("#block-one .relation")).to_have_text("Needed, done")
    expect(page.locator("#block-three .relation")).to_have_text("On the way: 2")
    panel.get_by_role("button", name="Close").press("Enter")
    expect(button).to_be_focused()
    # On a phone the list is the tree, and a link from a block opens its way.
    page.set_viewport_size({"width": 320, "height": 800})
    _ = page.goto(f"{base}/blocks/five/en.html")
    page.get_by_role("link", name="Show it in the tree").click()
    expect(page.locator(".drawing")).to_be_hidden()
    expect(page.locator("#block-five #panel")).to_be_visible()
    assert overflow(page) <= 0, f"way: sideways {overflow(page)}px"
    # The end of a block names what can start now.
    _ = page.goto(f"{base}/blocks/two/en.html")
    expect(page.locator("#opens h2")).to_have_text("What this block opens")
    page.locator("#mark-done input").check()
    expect(page.locator("#opens li .state")).to_contain_text("Still needs: three EN")
    _ = page.goto(f"{base}/blocks/three/en.html")
    page.locator("#mark-done input").check()
    expect(page.locator("#opens h2")).to_have_text("You can now start")
    assert overflow(page) <= 0, f"opens: sideways {overflow(page)}px"
    context.close()


def live_links(browser: Browser, work: Path, errors: list[str]) -> None:
    """With live progress, drawn (SVG) links and links of the panel open connected pages."""
    base = build_tree(work, "live", 1)
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    lms = "https://lms.example.org"
    token = {"token": "t" * 64, "expires_in": 3600, "log": "ann", "session": "first"}

    def answer(route: Route) -> None:
        address, method = route.request.url, route.request.method
        headers = {
            "access-control-allow-origin": "*",
            "access-control-allow-headers": "*, authorization",
        }
        if address.startswith(f"{lms}/connect"):
            back = "decodeURIComponent(location.hash.split('&page=')[1]) + '#lms-code=good'"
            route.fulfill(
                content_type="text/html", body=f"<script>location.replace({back})</script>"
            )
        elif address.endswith("/-/live.json"):
            route.fulfill(
                json={"format": "course-live/1", "url": f"{lms}/live", "connect": f"{lms}/connect"}
            )
        elif address.endswith("/token"):
            route.fulfill(json=token, headers=headers)
        elif method == "GET":
            route.fulfill(json={"format": "course-progress/2", "events": []}, headers=headers)
        else:
            route.fulfill(json={"added": 0}, headers=headers)

    context.route(re.compile(r"/-/live\.json$|^https://lms\.example\.org/"), answer)

    def connected(page: Page) -> None:
        page.wait_for_function("history.state?.courseLive")
        assert "lms-" not in page.url, page.url

    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/tree.en.html#lms-connect")
    connected(page)
    drawn = page.locator('.box[data-block="demo/four"]')
    drawn.click()
    listed = page.locator("#panel .way-list a").first
    expect(listed).to_be_visible()
    for link in (drawn, listed):
        with context.expect_page() as opened:
            link.click(modifiers=["Control"])
        connected(opened.value)
        opened.value.close()
    listed.click()
    page.wait_for_url("**/blocks/one/en.html")
    connected(page)
    assert page.evaluate("sessionStorage.length") == 0, "the access stayed in the tab's storage"
    context.close()


def updated(browser: Browser, work: Path, errors: list[str]) -> None:
    """A block finished at version 1 says what version 3 brought, and stays done."""
    old, new = build_tree(work, "before", 1), build_tree(work, "after", 3)
    context = browser.new_context(viewport={"width": 320, "height": 800})
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{old}/blocks/one/en.html")
    page.locator("#mark-done input").check()
    saved = page.evaluate(STORED)
    assert json.loads(saved)["events"][-1]["version"] == 1
    _ = page.goto(f"{new}/blocks/one/en.html")
    box = page.locator("#updated")
    expect(box).to_be_hidden()
    page.evaluate("text => localStorage.setItem('course-progress/2', text)", saved)
    _ = page.reload()
    expect(box).to_contain_text("New 3.")
    expect(box).to_contain_text("New 2.")
    expect(page.locator("#mark-done input")).to_be_checked()
    assert overflow(page) <= 0, f"updated: sideways {overflow(page)}px"
    _ = page.screenshot(path=work / "updated.png")
    _ = page.goto(f"{new}/index.en.html")
    expect(page.locator("#updated-count")).to_contain_text("1")
    _ = page.goto(f"{new}/news.en.html")
    expect(page.locator(".news .updated:visible")).to_have_count(2)
    _ = page.goto(f"{new}/blocks/one/en.html")
    press(page, box.get_by_role("button"))
    expect(box).to_be_hidden()
    expect(page.locator("#mark-done input")).to_be_checked()
    _ = page.reload()
    expect(box).to_be_hidden()
    expect(page.locator("#mark-done input")).to_be_checked()
    context.close()


def looks(browser: Browser, base: str, work: Path, errors: list[str]) -> None:
    """Light and dark, every language, a screen of 320 px: nothing scrolls sideways."""
    for scheme in ("light", "dark"):
        for lang in LANGUAGES:
            context = browser.new_context(
                color_scheme=scheme, viewport={"width": 320, "height": 800}
            )
            page = watched(context.new_page(), errors)
            _ = page.goto(f"{base}/blocks/one/{lang}.html")
            page.locator("#progress summary").click()
            assert overflow(page) <= 0, f"{lang} {scheme}: sideways {overflow(page)}px"
            for number in (1, 2):
                assert overflow(page) <= 0, f"{lang} {scheme} {number}: {overflow(page)}px"
                page.locator(".run input").first.check()
                page.locator(".run button[type=submit]").click()
                assert overflow(page) <= 0, f"{lang} {scheme} {number} answered: {overflow(page)}px"
                _ = page.screenshot(
                    path=work / f"quiz-{lang}-{scheme}-{number}.png", full_page=True
                )
                page.locator(".run > button:not([hidden]):not([type=submit])").click()
            context.close()


def long_words(browser: Browser, work: Path, errors: list[str]) -> None:
    """A long course title and a long word in a block's title on a phone: all is shown, nothing scrolls sideways."""
    course, title = work / "long-course", "Presenting: charts, dashboards and slides that people act on"
    shutil.rmtree(course, ignore_errors=True)
    long = "'Спостережуваність-і-найнеймовірніший-заголовок'"
    blocks = (block("one") + block("two", "one")).replace("uk: 'two UK'", f"uk: {long}")
    assert long in blocks
    path = "\n  - {id: standard, title: {uk: S, en: S}, blocks: [one, two]}"
    write_course(
        course, manifest("demo", blocks, path, f"title: {{uk: '{title}', en: '{title}'}}\n")
    )
    _ = course_site.build_site(course, work / "long-site")
    base = serve(work / "long-site")
    context = browser.new_context(viewport={"width": 375, "height": 812})
    page = watched(context.new_page(), errors)
    for name in ("index", "blocks/one/", "blocks/two/"):
        for lang in ("uk", "en"):
            address = f"{name}{'.' if name == 'index' else ''}{lang}.html"
            _ = page.goto(f"{base}/{address}")
            assert overflow(page) <= 0, f"{address}: sideways {overflow(page)}px"
            cut = page.locator("header .home").evaluate(
                "e => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1"
            )
            assert not cut, f"{address}: the title in the bar is cut off"
            box = page.locator("header .ui-lang")
            assert box.locator("a").count() == 2
            cut = box.evaluate("e => e.scrollWidth > e.clientWidth + 1")
            assert not cut, f"{address}: the switch of languages is cut off"
    _ = page.screenshot(path=work / "long-words.png")
    context.close()


def due_today(browser: Browser, base: str, work: Path, errors: list[str]) -> None:
    """The page of what is due: by keyboard, after an old wrong answer; 320 px; without scripts."""
    context = browser.new_context(viewport={"width": 320, "height": 800})
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/due.en.html")
    expect(page.get_by_text("Nothing is due today.")).to_be_visible()
    old = [
        {
            "id": f"old{n}",
            "at": "2026-01-01T10:00:00Z",
            "day": "2026-01-01",
            "type": "answer",
            "q": q,
            "rev": 1,
            "result": "wrong",
        }
        for n, q in enumerate(["demo/one#string-move", "demo/one#two-right", "other/x#q"])
    ]
    log = json.dumps({"format": "course-progress/2", "events": old})
    _ = page.evaluate("log => localStorage.setItem('course-progress/2', log)", log)
    _ = page.reload()
    expect(page.locator(".run legend")).to_have_text("Question 1 of 2")
    expect(page.get_by_text("The course other may have questions to review.")).to_be_visible()
    expect(page.locator(".questions")).to_be_hidden()
    assert overflow(page) <= 0, f"due: sideways {overflow(page)}px"
    page.locator("#quiz .limit select").focus()
    number = 0
    while page.locator(".run legend").count():
        number += 1
        answer_by_keyboard(page)
        _ = page.screenshot(path=work / f"due-{number}.png", full_page=True)
        assert overflow(page) <= 0, f"due {number}: sideways {overflow(page)}px"
        page.locator(".run > button:not([hidden]):not([type=submit])").focus()
        page.keyboard.press("Enter")
    expect(page.locator(".run")).to_contain_text("of 2")
    _ = page.reload()
    expect(page.get_by_text("Nothing is due today.")).to_be_visible()
    context.close()

    context = browser.new_context(java_script_enabled=False)
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/due.uk.html")
    # A text selector skips `noscript`; the element itself is asked.
    expect(page.locator("noscript p")).to_be_visible()
    expect(page.locator("noscript p")).to_contain_text("Для повторення потрібен JavaScript")
    expect(page.locator(".questions")).to_be_hidden()
    context.close()


def with_a_third(route: Route) -> None:
    """Give the page of what is due a third question: a copy of the second one."""
    response = route.fetch()
    body = response.text()
    start = body.index('<li data-id="two-right"')
    end = body.index("</li></ul></details></li>", start) + len("</li></ul></details></li>")
    copy = body[start:end].replace('data-id="two-right"', 'data-id="third"')
    route.fulfill(response=response, body=body[:end] + copy + body[end:])


def day_is_done(browser: Browser, base: str, errors: list[str]) -> None:
    """The limit of the day is used up and more wait: the page says so and offers to go on."""
    context = browser.new_context()
    page = watched(context.new_page(), errors)
    _ = page.route("**/due.en.html", with_a_third)
    _ = page.goto(f"{base}/due.en.html")
    today = page.evaluate("new Date().toLocaleDateString('sv')")
    old = [
        {
            "id": f"o{n}",
            "at": "2026-01-01T10:00:00Z",
            "day": "2026-01-01",
            "type": "answer",
            "q": q,
            "rev": 1,
            "result": "right",
        }
        for n, q in enumerate(["demo/one#string-move", "demo/one#two-right"])
    ]
    old.append(
        {
            "id": "today",
            "at": "2026-01-01T11:00:00Z",
            "day": today,
            "type": "answer",
            "q": "demo/one#string-move",
            "rev": 1,
            "result": "right",
        }
    )
    log = json.dumps({"format": "course-progress/2", "events": old})
    _ = page.evaluate("log => localStorage.setItem('course-progress/2', log)", log)
    _ = page.evaluate("localStorage.setItem('course-due-limit', '1')")
    _ = page.reload()
    expect(page.get_by_text("Done today: 1. Still waiting: 1.")).to_be_visible()
    expect(page.get_by_text("Nothing is due today.")).to_have_count(0)
    page.get_by_role("button", name="Go on with more").focus()
    page.keyboard.press("Enter")
    expect(page.locator(".run legend")).to_have_text("Question 1 of 1")
    expect(page.locator(".run legend")).to_be_focused()
    # Twice the limit is done already, as after going on once; a reload forgets that the learner went on.
    both = [
        {**old[-1], "id": f"t{n}", "q": q}
        for n, q in enumerate(["demo/one#string-move", "demo/one#two-right"])
    ]
    third = {**old[0], "id": "o3", "q": "demo/one#third"}
    log = json.dumps({"format": "course-progress/2", "events": [*old[:2], third, *both]})
    _ = page.evaluate("log => localStorage.setItem('course-progress/2', log)", log)
    _ = page.reload()
    expect(page.get_by_text("Done today: 2. Still waiting: 1.")).to_be_visible()
    page.get_by_role("button", name="Go on with more").click()
    expect(page.locator(".run legend")).to_have_text("Question 1 of 1")
    context.close()


def speed(browser: Browser, base: str, errors: list[str]) -> None:
    """One answer with 15,000 events in this browser's storage."""
    context = browser.new_context()
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/blocks/one/en.html")
    events = [
        {
            "id": f"m{n:015}",
            "at": "2026-01-01T10:00:00Z",
            "day": "2026-01-01",
            "type": "answer",
            "q": f"demo/one#q{n % 200}",
            "rev": 1,
            "result": "right",
            "seed": 1,
            "pick": ["a"],
        }
        for n in range(15000)
    ]
    log = json.dumps({"format": "course-progress/2", "events": events})
    _ = page.evaluate("log => localStorage.setItem('course-progress/2', log)", log)
    _ = page.reload()
    taken = page.evaluate(
        """() => {
          const times = [];
          for (let turn = 0; turn < 9; turn += 1) {
            const start = performance.now();
            window.courseProgress.add({type: 'answer', q: 'demo/one#x', rev: 1, result: 'right'});
            times.push(performance.now() - start);
          }
          return times.sort((a, b) => a - b)[4];
        }"""
    )
    print(f"one answer with 15,000 events: median {taken:.0f} ms")
    context.close()


def press(page: Page, locator: Locator, key: str = "Enter") -> None:
    """Press a key on an element that the keyboard can reach."""
    locator.focus()
    expect(locator).to_be_focused()
    page.keyboard.press(key)


def every_type(browser: Browser, base: str, work: Path, errors: list[str]) -> None:
    """`output`, `line`, `order` and `open` by keyboard at 320 px; what was typed is not kept."""
    context = browser.new_context(viewport={"width": 320, "height": 800})
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/blocks/two/en.html")
    legend = page.locator(".run legend")
    result = page.locator(".run .result")
    submit = page.locator(".run button[type=submit]")
    onward = page.locator(".run > button:not([hidden]):not([type=submit])")

    def seen(name: str) -> None:
        assert overflow(page) <= 0, f"{name}: sideways {overflow(page)}px"
        _ = page.screenshot(path=work / f"type-{name}.png", full_page=True)

    expect(legend).to_have_text("Question 1 of 4")
    press(page, submit)
    expect(result).to_have_text("Write your answer first.")
    press(page, page.locator(".run textarea"), "a")
    page.keyboard.press("Backspace")
    page.keyboard.type("a <b>   \n  c\n\n")
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    expect(result).to_have_text("Correct")
    expect(page.locator(".run > .answers li").first).to_contain_text("Your answer")
    seen("output")
    press(page, onward)

    press(page, page.locator(".run input").first, "ArrowDown")
    page.keyboard.press("ArrowDown")
    press(page, submit)
    expect(result).to_have_text("Correct")
    seen("line")
    press(page, onward)

    lines = page.locator(".run .lines li")
    expect(lines).to_have_count(5)
    wanted = ["let mut n = 0;", "while n < 3 {", "    n += 1;", "}"]
    for place, line in enumerate(wanted):
        while True:
            shown = lines.locator("code").all_text_contents()
            if shown.index(line) == place:
                break
            up = lines.nth(shown.index(line)).locator("button").first
            press(page, up)
            # The focus stays on the button of the line that moved.
            expect(lines.nth(shown.index(line) - 1).locator("button").first).to_be_focused()
            expect(page.locator(".run .moved")).to_contain_text(
                f"Line moved to place {shown.index(line)}"
            )
    expect(lines.nth(4).get_by_role("checkbox")).to_have_accessible_name("Not needed: n = 3")
    press(page, lines.nth(4).locator("input"), "Space")
    seen("order")
    press(page, submit)
    expect(result).to_have_text("Correct")
    press(page, onward)

    press(page, page.locator(".run textarea"), "a")
    page.keyboard.type(" secret words of mine")
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    expect(result).to_have_text("Compare, then rate your answer.")
    expect(page.locator(".run > .answers strong").last).to_have_text("owner")
    seen("open")
    press(page, page.get_by_role("button", name="Partly"))
    expect(result).to_have_text("Partly")
    expect(page.get_by_role("button", name="Partly")).to_have_count(0)
    press(page, onward)
    expect(page.locator(".run p").first).to_have_text("Right: 3 of 4")
    stored = page.evaluate(STORED)
    assert "secret words" not in stored and "a <b>" not in stored, stored
    found = [event["result"] for event in json.loads(stored)["events"]]
    assert sorted(found) == ["partly", "right", "right", "right"], found
    context.close()

    context = browser.new_context(java_script_enabled=False, viewport={"width": 320, "height": 800})
    page = watched(context.new_page(), errors)
    _ = page.goto(f"{base}/blocks/two/en.html")
    for summary in page.locator(".questions summary").all():
        press(page, summary)
    for words in ("Two lines, not one.", "was moved.", "It skips the loop.", "freed once"):
        expect(page.get_by_text(words).first).to_be_visible()
    expect(page.locator("textarea")).to_have_count(0)
    assert overflow(page) <= 0, f"types without scripts: sideways {overflow(page)}px"
    _ = page.screenshot(path=work / "type-no-script.png", full_page=True)
    context.close()


def feedback(browser: Browser, work: Path, errors: list[str]) -> None:
    """`course serve` at 320 px by keyboard: the reply and the learner's words are shown as text."""
    course = work / "tutor-course"
    shutil.rmtree(course, ignore_errors=True)
    write_course(course, manifest("demo", block("one")))
    open_question = KINDS[KINDS.index("  - id: say-why") :]
    _ = (course / "blocks" / "one" / "quiz.yaml").write_text(
        "format: quiz/1\nshuffle: false\nquestions:\n" + open_question, "utf-8"
    )
    model = Model()
    model.tags = []
    model.content = reply(
        {"n": 1, "verdict": "said", "quote": "one owner <img"},
        {"n": 2, "verdict": "said", "quote": "<img src=x onerror=alert(1)>"},
    )
    started(model)
    tutor = course_tutor.Tutor(course_tutor.model_address(model.url), "", 10)
    server = course_serve.prepare_server(course, work / "served", 0, tutor)
    started(server)
    context = browser.new_context(viewport={"width": 320, "height": 800})
    page = context.new_page()
    # The console reports the refused request without a model; only errors of scripts count here.
    page.on("pageerror", lambda error: errors.append(str(error)))
    _ = page.goto(f"http://{server.host}/blocks/one/en.html")
    press(page, page.locator(".run textarea"), "a")
    page.keyboard.type(" one owner <img src=x onerror=alert(1)>")
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    ask = page.get_by_role("button", name="Ask the local model")
    cancel = page.get_by_role("button", name="Cancel")
    status = page.locator(".tutor [role=status]")
    expect(page.locator(".tutor")).to_contain_text(f"127.0.0.1:{model.server_address[1]}")
    expect(status).to_have_attribute("aria-live", "polite")
    expect(cancel).to_be_hidden()
    press(page, ask)
    expect(status).to_contain_text("ollama serve")
    expect(ask).to_be_focused()
    model.tags = [{"name": "small:1b"}]
    model.mode = "watched"
    page.keyboard.press("Enter")
    assert model.asked.wait(10)
    press(page, cancel)
    expect(status).to_have_text("Cancelled.")
    expect(ask).to_be_focused()
    assert model.hung_up.wait(5), "cancel did not end the model call"
    # A reply that comes late leaves the focus where the learner is.
    model.mode = "held"
    page.keyboard.press("Enter")
    page.locator(".run textarea").focus()
    model.release.set()
    items = page.locator(".tutor li")
    expect(items).to_have_text(
        ["one owner: said one owner <img", "freed once: said <img src=x onerror=alert(1)>"]
    )
    expect(status).to_contain_text("You set the rating.")
    expect(page.locator(".run textarea")).to_be_focused()
    expect(cancel).to_be_hidden()
    expect(page.locator(".run img")).to_have_count(0)
    expect(page.get_by_role("button", name="Partly")).to_be_visible()
    assert overflow(page) <= 0, f"feedback: sideways {overflow(page)}px"
    # Asking for feedback logs nothing.
    assert page.evaluate(STORED) is None
    _ = page.screenshot(path=work / "feedback.png", full_page=True)
    # The next question, or here the result, ends a call that still runs.
    model.mode = "watched"
    model.hung_up.clear()
    model.asked.clear()
    press(page, ask)
    assert model.asked.wait(10)
    press(page, page.get_by_role("button", name="Partly"))
    press(page, page.locator(".run > button:not([hidden]):not([type=submit])"))
    assert model.hung_up.wait(5), "leaving the question did not end the model call"
    context.close()
    for running in (server, model):
        running.shutdown()
        running.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("work", type=Path)
    _ = parser.add_argument("--browser", default=None)
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    base = serve(build(work))
    errors: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.browser)
        keyboard_run(browser, base, work, errors)
        print("keyboard only: ok")
        warm_up(browser, work, errors)
        print("warm-up: ok")
        known(browser, work, errors)
        print("I know this and the weakest blocks: ok")
        explainer(browser, work, errors)
        print("explainer: ok")
        without_scripts(browser, base, errors)
        print("scripts off: ok")
        first_page(browser, work, errors)
        print("first page, paths, search, copy: ok")
        way(browser, work, errors)
        print("the way to a block, what it opens: ok")
        live_links(browser, work, errors)
        print("live progress, links of the tree: ok")
        updated(browser, work, errors)
        print("updated since it was finished: ok")
        looks(browser, base, work, errors)
        print("320 px, light and dark, every language: ok")
        long_words(browser, work, errors)
        print("long titles on a phone: ok")
        answer_log(browser, base, work, errors)
        print("export, two imports, a bad file, clear: ok")
        old_marks(browser, base, errors)
        print("old marks: ok")
        warnings(browser, base, work, errors)
        print("failing storage and Safari warnings: ok")
        due_today(browser, base, work, errors)
        print("due today: ok")
        speed(browser, base, errors)
        day_is_done(browser, base, errors)
        print("day done, go on: ok")
        every_type(browser, base, work, errors)
        print("output, line, order, open: ok")
        feedback(browser, work, errors)
        print("feedback of a local model (stand-in): ok")
        browser.close()
    if errors:
        sys.exit(f"errors in the console: {errors}")
    print("browser check: passed")


if __name__ == "__main__":
    main()
