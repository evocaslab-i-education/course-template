"""The static site: one page per block and language, and an index of the paths."""

from __future__ import annotations

import hashlib
import hmac
import html
import json
import re
import shutil
import sys
from pathlib import Path, PurePosixPath
from typing import NamedTuple, cast

from course_around import around_parts, blocks_script, news_body, node_of
from course_atlas import atlas, atlas_drawing
from course_check import catalogue_problems
from course_closed import block_anchor
from course_exercises import exercises
from course_feedback import report_line, repository, repository_problems
from course_home import Card, Home, Route, duration, home_body
from course_look import (
    Entry,
    contents,
    few_boxes,
    framed_code,
    icon,
    marked_notes,
    sections,
    summary,
    without_need,
)
from course_map import (
    LICENCE_URLS,
    Block,
    Course,
    CoursePath,
    Courses,
    Node,
    all_refs,
    closure,
    course_title,
    find_block,
    is_closed,
    label,
    load_all,
    parse_ref,
    resolve,
    text_url,
    words,
)
from course_markdown import QUIZ_FILE, sentence_html, study_items
from course_materials import block_times, materials_section, read_numbers, time_lines
from course_offline import Found, found_page, search_script, zip_site
from course_optional import deeper
from course_pages import left_out, page_problems
from course_pictures import PICTURES_FILE, parse_pictures, with_pictures
from course_quiz import (
    Placed,
    Question,
    Renderers,
    due_section,
    know_box,
    parse_quiz,
    quiz_section,
    quizzed_script,
    scripts,
    warm_questions,
    warm_section,
)
from course_rounds import earlier, later
from course_simple import simple_parts
from course_sources import archive_files, denied, fetch, git_bytes
from course_steps import STEPS_FILE, parse_explainer, steps_script, steps_section
from course_study import (
    STUDY_FILES,
    block_files,
    estimated_tokens,
    local_files,
    pack_text,
)
from course_tasks import task_files, tasks_section
from course_tree import (
    About,
    TreeNode,
    drawing,
    progress_key,
    tree_body,
    tree_data,
    was_data,
    was_keys,
)
from markdown_it import MarkdownIt

# The schemes a text may link to; anything else stays plain text.
LINK_SCHEMES = {"http", "https", "mailto"}
SCHEME = re.compile(r"([^/?#]*?):")
# The files of a shared block that the site copies. A page or an image with a script (HTML, SVG)
# would run on our host, so only these types pass.
SHARED_SUFFIXES = {
    *{".py", ".rs", ".toml", ".txt", ".sh", ".ps1", ".json", ".csv", ".yaml", ".yml", ".lock"},
    *{".png", ".jpg", ".jpeg", ".gif", ".webp"},
}
PAGE = """<!doctype html>
<html lang="{lang}"{start}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
{alternates}<script src="{up}ui/theme-init.js"></script>
<link rel="stylesheet" href="{up}ui/tokens.css">
<link rel="stylesheet" href="{up}ui/ui.css">
<link rel="stylesheet" href="{up}ui/parts.css">
<link rel="stylesheet" href="{up}ui/code.css">
<link rel="stylesheet" href="{up}course.css">
{styles}<script src="{up}ui/ui.js" defer></script>
<script src="{up}quizzed.{lang}.js" defer></script>
<script src="{up}course_schedule.js" defer></script>
<script src="{up}course_progress.js" defer></script>
<script src="{up}blocks.{lang}.js" defer></script>
<script src="{up}course_updates.js" defer></script>
<script src="{up}course_share.js" defer></script>
<script src="{up}course.js" defer></script>
</head>
<body data-course="{id}">
<a class="skip" href="#content">{skip}</a>
<header>
<a class="home" href="{up}index.{lang}.html">{course}</a>
<nav>{nav}</nav>
<div id="menu" popover>
<nav class="narrow">{nav}</nav>
{themes}</div>
{picker}<button type="button" class="menu" popovertarget="menu">
<span class="narrow">{menu_icon}<span class="only-read">{menu}</span></span>
<span class="wide">{theme_icon}<span class="only-read">{theme}</span></span>
</button>
</header>
<main id="content">
{body}
{progress}</main>
<footer>
<a href="{up}index.{lang}.html">{course}</a>
{nav}
{front}</footer>
</body>
</html>
"""
ASSETS = (
    "course.css",
    "course.js",
    "course_around.css",
    "course_around.js",
    "course_home.css",
    "course_home.js",
    "course_pictures.css",
    "course_steps.css",
    "course_tree.css",
    "course_tree.js",
    "course_live.js",
    "course_progress.js",
    "course_schedule.js",
    "course_share.js",
    "course_kinds.css",
    "course_kinds.js",
    "course_quiz.js",
    "course_results.js",
    "course_search.js",
    "course_steps.js",
    "course_tasks.css",
    "course_tasks.js",
    "course_updates.js",
)
# An answer that a text folds: `<details>`, `<summary>` and the rest, as rendered (HTML is escaped).
FOLD_START = r"<p>&lt;details&gt;\s*(?:</p>\s*<p>)?&lt;summary&gt;(.*?)&lt;/summary&gt;</p>"
FOLD = re.compile(FOLD_START + r"(.*?)<p>&lt;/details&gt;</p>", re.DOTALL)
# The static files of evocaslab/ui at the tag that kit.json names; `just ui-update` replaces them.
KIT = Path(__file__).with_name("course_ui")


def is_safe_link(url: str) -> bool:
    """Say whether a text may link to an address: a relative one or a known scheme."""
    scheme = SCHEME.match(url)
    return scheme is None or scheme.group(1).lower() in LINK_SCHEMES


def inside(out: Path, path: Path) -> Path:
    """Return a path of the site; one outside its folder stops the build."""
    if not path.resolve().is_relative_to(out.resolve()):
        message = f"site: {path} is outside {out}"
        raise SystemExit(message)
    return path


def folded(body: str) -> str:
    """Give a closed answer in a text its tags back: `<details>` and `<summary>`, no other HTML."""
    return FOLD.sub(r"<details><summary>\1</summary>\2</details>", body)


def study_links(body: str, entries: list[Entry], lang: str) -> str:
    """Lead the links to a self-check and to hints to the page that shows them.

    On the site they are parts of the page of their block, not pages of their own.
    """
    say = words("site", lang)
    for name in STUDY_FILES:
        # The last one: a lesson can have a heading with the same words.
        found = [entry.anchor for entry in entries if entry.title == say[name]]
        if found:
            body = body.replace(f'href="{name}.{lang}.html"', f'href="#{html.escape(found[-1])}"')
        other = re.compile(
            rf'href="((?:\.\./)+[^":#]*/){re.escape(name)}\.([a-z-]+)\.html(?:#[^"]*)?"'
        )
        body = other.sub(r'href="\1\2.html"', body)
    return body


def render(markdown: str, pages: dict[str, str] | None = None) -> str:
    """Render a block text; links to block texts point to their pages (`pages`: address -> page)."""
    parser = MarkdownIt("commonmark", {"html": False}).enable("table")
    parser.validateLink = is_safe_link
    body = folded(simple_parts(parser, markdown))
    # Wide code and tables scroll in their own box: the keyboard must reach it (WCAG 2.1.1).
    body = re.sub(r"<(pre|table)>", r'<\1 tabindex="0">', body)
    body = re.sub(r'href="(?![a-z]+:)([^"#]*)\.md(#[^"]*)?"', r'href="\1.html\2"', body)
    for address, target in (pages or {}).items():
        body = body.replace(f'href="{address}"', f'href="{target}"')
    return body


def render_line(markdown: str) -> str:
    """Render a heading or another single line."""
    parser = MarkdownIt("commonmark", {"html": False})
    parser.validateLink = is_safe_link
    return cast("str", parser.renderInline(markdown))


RENDER = Renderers(render_line, render)


def anchor(url: str, text: str) -> str:
    """Return a link with both parts escaped."""
    return f'<a href="{html.escape(url)}">{html.escape(text)}</a>'


def source_note(source: Course, block: Block, node: Node, lang: str) -> str:
    """Return the attribution under a shared text: source, authors, licence, no changes."""
    licence = block.get("licence") or source.get("licence", "")
    url = LICENCE_URLS.get(licence)
    text = words("site", lang)["source"].format(
        source=anchor(text_url(*node, lang), source["course"]),
        commit=node[0].partition("@")[2][:12],
        authors=html.escape(block.get("authors") or source.get("authors", "")),
        licence=anchor(url, licence) if url else html.escape(licence),
    )
    return f"<hr>\n<p><small>{text}</small></p>\n"


def see_section(block: Block, lang: str) -> str:
    """Return the "see also" list of a block page, or an empty string."""
    say = words("site", lang)
    items: list[str] = []
    for link in block.get("see", []):
        title, url = link["title"].get(lang, link["ref"]), link.get("url")
        safe = url is not None and url.startswith("https://")
        shown = anchor(url, title) if url and safe else html.escape(title)
        items.append(f"<li>{shown} ({say.get(parse_ref(link['ref']).kind, '')})</li>")
    if not items:
        return ""
    return f"<h2>{say['see']}</h2>\n<ul>{''.join(items)}</ul>\n"


def shared_folder(courses: Courses, node: Node) -> str:
    """Return the site folder of a shared block."""
    commit = node[0].partition("@")[2]
    return f"shared/{courses[node[0]]['course']}-{commit[:12]}/{node[1]}"


def copy_shared_files(files: dict[str, bytes], target: Path) -> list[str]:
    """Copy the example files of a shared block; no texts.

    Return the files that were left out because of their type.
    """
    refused: list[str] = []
    target.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        path = PurePosixPath(name)
        if path.suffix == ".md":
            continue
        if path.suffix.lower() not in SHARED_SUFFIXES:
            refused.append(name)
            continue
        file = inside(target, target / path)
        file.parent.mkdir(parents=True, exist_ok=True)
        _ = file.write_bytes(content)
    return refused


def shared_texts(
    courses: Courses, out: Path, *, strict: bool = False
) -> dict[tuple[Node, str], str]:
    """Copy the reachable shared blocks into the site; return their texts by block and language."""
    texts: dict[tuple[Node, str], str] = {}
    unreachable: set[str] = set()
    for node in closure(courses, all_refs(courses[""])):
        key = node[0]
        if not key or key in unreachable or is_closed(courses, node):
            continue
        repository = fetch(key)
        if repository is None:
            unreachable.add(key)
            repo, _, commit = key.partition("@")
            print(
                f"warning: no access to {repo} at {commit[:12]}: the site links to it",
                file=sys.stderr,
            )
            continue
        # Offline and here, because a text that is out does not come back.
        if problem := denied(key, repository):
            raise SystemExit(problem)
        target = inside(out, out / shared_folder(courses, node))
        refused = copy_shared_files(archive_files(repository, node), target)
        if refused:
            message = f"{label(courses, node)}: file type not copied: {', '.join(refused)}"
            if strict:
                raise SystemExit(message)
            print(f"warning: {message}", file=sys.stderr)
        for lang in courses[""]["languages"]:
            place = f"{key.partition('@')[2]}:blocks/{node[1]}/{lang}.md"
            text = git_bytes(repository, "show", place)
            if text is not None:
                texts[node, lang] = text.decode("utf-8")
    return texts


class Sheet(NamedTuple):
    """A page that exists once per language, such as `blocks/intro/{lang}.html`."""

    lang: str
    title: str
    # The address from the root of the site, with `{lang}` in it.
    address: str
    # The languages it has.
    languages: list[str]
    # The styles that only this kind of page needs.
    styles: tuple[str, ...] = ()

    @property
    def up(self) -> str:
        """Return the way from this page to the root of the site."""
        return "../" * self.address.count("/")


def alternates(course: Course, sheet: Sheet) -> str:
    """Return the `hreflang` links of a page: itself, its other languages and the default one."""
    if len(sheet.languages) == 1:
        return ""
    site = course.get("site", "")
    links = [(lang, sheet.address.format(lang=lang)) for lang in sheet.languages]
    first = course["language"] if course["language"] in sheet.languages else sheet.languages[0]
    links.append(("x-default", sheet.address.format(lang=first)))
    # A pinned course of a roadmap writes `site`: it is text, never markup.
    base = html.escape(site or sheet.up)
    return "".join(
        f'<link rel="alternate" hreflang="{html.escape(lang)}" href="{base}{address}">\n'
        for lang, address in links
    )


def picker(sheet: Sheet) -> str:
    """Return the language switch: every language leads to the same page in it."""
    if len(sheet.languages) == 1:
        return ""
    links: list[str] = []
    for lang in sheet.languages:
        name = words("language", lang)
        # The name of a link holds its visible text (WCAG 2.5.3): "UA, Українська".
        label = html.escape(f"{name['label']}, {name['name']}")
        now = ' aria-current="true"' if lang == sheet.lang else ""
        code = html.escape(lang)
        link = (
            f'<a href="{sheet.up}{sheet.address.format(lang=code)}" lang="{code}"'
            f' data-lang="{code}" aria-label="{label}"{now}>{html.escape(name["label"])}</a>'
        )
        links.append(link)
    group = html.escape(words("site", sheet.lang)["languages"])
    return (
        f'<div class="ui-lang" data-ui-lang role="group" aria-label="{group}">'
        f"{''.join(links)}</div>\n"
    )


def theme_switch(lang: str) -> str:
    """Return the theme switch of the kit; the style hides it until its script runs."""
    say = words("site", lang)
    choices = "".join(
        f'<label><input type="radio" name="ui-theme" value="{theme}"> {say[theme]}</label>'
        for theme in ("light", "dark", "system")
    )
    return (
        f"<ui-theme-switch><fieldset><legend>{say['theme']}</legend>{choices}</fieldset>"
        "</ui-theme-switch>\n"
    )


def progress_box(lang: str, up: str) -> str:
    """Return the export, import, weak blocks and warnings of the log; hidden without the script."""
    say = words("progress", lang)
    shown = {"progress", "about", "safari", "import"}
    data = " ".join(
        f'data-{key}="{html.escape(text)}"' for key, text in say.items() if key not in shown
    )
    return (
        f'<section id="progress" {data} data-up="{up}" hidden>\n'
        f'<p role="alert"></p>\n<p class="safari" hidden>{say["safari"]}</p>\n'
        f"<details><summary>{say['progress']}</summary>\n<p data-private>{say['about']}</p>\n"
        '<div class="weak"></div>\n'
        f'<p><button type="button" class="ui-chip export">{say["export"]}</button></p>\n'
        f'<p><label>{say["import"]} <input type="file" accept=".json,application/json">'
        f"</label></p>\n{share_box(lang)}</details>\n"
        '<p role="status"></p>\n<p class="live" role="status"></p>\n'
        '<div class="offer"></div>\n</section>\n'
    )


def share_box(lang: str) -> str:
    """Return the preview and the saving of a share file; course_share.js fills and shows it."""
    say = words("share", lang)
    return (
        f'<div class="share" data-empty="{html.escape(say["empty"])}"'
        f' data-saved="{html.escape(say["saved"])}" hidden>\n<p data-private>{say["about"]}</p>\n'
        f'<p><button type="button" class="ui-chip show">{say["show"]}</button></p>\n'
        '<div class="shown" hidden><pre tabindex="0"></pre>\n'
        f'<p><button type="button" class="ui-chip save">{say["save"]}</button></p></div>\n'
        '<p role="status"></p>\n</div>\n'
    )


def site_links(site: SiteBuild, sheet: Sheet) -> str:
    """Return the links to the pages beside the blocks; the current one is marked."""
    say = words("site", sheet.lang)
    pages = [("tree", say["tree"])]
    if sheet.lang in site.due:
        pages.append(("due", words("due", sheet.lang)["due"]))
    if any(node["changes"] for node in site.nodes):
        pages.append(("news", words("news", sheet.lang)["news"]))
    links: list[str] = []
    for name, text in pages:
        now = ' aria-current="page"' if sheet.address.startswith(f"{name}.") else ""
        address = f"{sheet.up}{name}.{sheet.lang}.html"
        links.append(f'<a href="{address}"{now}>{html.escape(text)}</a>')
    return "\n".join(links)


def page(site: SiteBuild, sheet: Sheet, body: str, *, start: bool = False) -> str:
    """Wrap a body in the page layout; the `start` page opens in the language of the reader."""
    course = site.courses[""]
    say = words("site", sheet.lang)
    return PAGE.format(
        lang=html.escape(sheet.lang),
        start=" data-start" if start else "",
        title=html.escape(sheet.title),
        alternates=alternates(course, sheet),
        styles="".join(
            f'<link rel="stylesheet" href="{sheet.up}{name}">\n' for name in sheet.styles
        ),
        id=html.escape(course["course"]),
        skip=say["skip"],
        course=html.escape(course_title(course, sheet.lang)),
        nav=site_links(site, sheet),
        menu=html.escape(say["menu"]),
        menu_icon=icon("menu"),
        theme=html.escape(say["theme"]),
        theme_icon=icon("theme"),
        picker=picker(sheet),
        themes=theme_switch(sheet.lang),
        body=body,
        progress=progress_box(sheet.lang, sheet.up),
        up=sheet.up,
        front=front_line(site, sheet.lang),
    )


def front_line(site: SiteBuild, lang: str) -> str:
    """Return the source, licence and report link; only a public course names its repository."""
    course = site.courses[""]
    say = words("site", lang)
    name = repository(site.root, course) if course.get("visibility") == "public" else None
    links: list[str] = []
    if name:
        links.append(anchor(f"https://github.com/{name}", say["repository"]))
    if licence := course.get("licence"):
        text = say["licensed"].format(licence=licence)
        url = LICENCE_URLS.get(licence)
        links.append(anchor(url, text) if url else html.escape(text))
    if name:
        links.append(anchor(f"https://github.com/{name}/issues/new/choose", say["report"]))
    return f'<p class="front">{" · ".join(links)}</p>\n' if links else ""


def study_section(files: dict[str, bytes], lang: str) -> str:
    """Return the self-check and the hints of a block; every answer and hint opens by itself."""
    say = words("site", lang)
    sections: list[str] = []
    for name in STUDY_FILES:
        text = files.get(f"{name}.{lang}.md")
        if text is None:
            continue
        sections.append(f"<h2>{say[name]}</h2>")
        for item in study_items(text.decode("utf-8")):
            sections.append(f"<h3>{render_line(item.title)}</h3>\n{render(item.body)}")
            sections += [
                f"<details><summary>{render_line(title)}</summary>\n{render(body)}</details>"
                for title, body in item.parts
            ]
    return "\n".join(sections)


def pack_box(pack: str, name: str, lang: str) -> str:
    """Return the download link and the copy button of a pack; the button needs the script."""
    say = words("site", lang)
    size = say["size"].format(characters=len(pack), tokens=estimated_tokens(pack))
    file = f"pack.{lang}.md"
    return (
        f'<section class="ui-card"><h2>{say["ai"]}</h2>\n<p>{say["pack"]} {size}</p>\n'
        f'<p><a href="{file}" download="{name}.{lang}.md">{say["download"]}</a>\n'
        f'<button type="button" id="copy-pack" class="ui-chip" hidden data-pack="{file}"'
        f' data-copied="{say["copied"]}" data-failed="{say["failed"]}">{say["copy"]}</button>'
        f'\n<span id="copy-status" role="status"></span></p></section>\n'
    )


class SiteBuild(NamedTuple):
    """What the pages of one build share."""

    root: Path
    out: Path
    courses: Courses
    # The address of a shared text -> its page in the site.
    pages: dict[str, str]
    strict: bool
    # The quizzes by language, filled while the block pages are written.
    quizzes: dict[str, list[Placed]]
    # The names in the learner's log of every block that has a page, also their old ones.
    blocks: set[str]
    commit: str | None
    # The block pages by language, for the search.
    found: dict[str, list[Found]]
    # A few words about each block, for the first page; filled while the block pages are written.
    notes: dict[tuple[Node, str], str]
    # The languages that get a page of what is due: known before the first page is written.
    due: set[str]
    # The nodes of the technology tree, filled before the first page is written.
    nodes: list[TreeNode]
    # Atlas, which draws the tree and the pictures; None: the tool does without it.
    program: Path | None


class Outline:
    """The parts of a block page, collected for its list of contents."""

    def __init__(self, lang: str) -> None:
        """Start an empty list."""
        self.lang: str = lang
        self.entries: list[Entry] = []
        self._taken: set[str] = set()

    def add(self, body: str) -> str:
        """Make a section of each heading, and list it."""
        text, entries = sections(body, self.lang, self._taken)
        self.entries += entries
        return text

    def keep(self, section: str) -> str:
        """List a section that has its own id, unchanged."""
        found = re.search(r'<section id="([^"]+)"[^>]*>\n<h2>(.*?)</h2>', section)
        if found:
            self.entries.append(Entry(found[1], found[2]))
        return section


def due_languages(site: SiteBuild, texts: dict[tuple[Node, str], str]) -> set[str]:
    """Return the languages in which some block has a quiz that can be read."""
    languages = site.courses[""]["languages"]
    own: list[Node] = [("", block["id"]) for block in site.courses[""]["blocks"]]
    found: set[str] = set()
    for node in dict.fromkeys([*own, *(node for node, _ in texts)]):
        files = block_files(site.root, node) or {}
        here = {lang for lang in languages if f"{lang}.md" in files} - found
        if here and QUIZ_FILE in files and parse_quiz(files[QUIZ_FILE], languages)[0]:
            found |= here
        if found == set(languages):
            break
    return found


def site_pack(site: SiteBuild, node: Node, lang: str) -> str | None:
    """Return the pack of a block; without `strict` a solved exercise only costs the pack."""
    try:
        return pack_text(site.root, site.courses, node, lang)
    except SystemExit as error:
        if site.strict:
            raise
        print(f"warning: {error}", file=sys.stderr)
        return None


def placed_quiz(
    site: SiteBuild, node: Node, lang: str, files: dict[str, bytes], folder: str
) -> Placed | None:
    """Return the quiz of a block at its page; without `strict` a broken one only costs the quiz."""
    if QUIZ_FILE not in files:
        return None
    quiz, problems = parse_quiz(files[QUIZ_FILE], site.courses[""]["languages"])
    if quiz is None:
        message = f"{label(site.courses, node)}/{QUIZ_FILE}: {'; '.join(problems)}"
        if site.strict:
            raise SystemExit(message)
        print(f"warning: {message}", file=sys.stderr)
        return None
    course, block = site.courses[node[0]], cast("Block", find_block(site.courses, node))
    return Placed(
        quiz,
        progress_key(course, block),
        was_keys(site.courses, node),
        block["title"].get(lang, block["id"]),
        f"{folder}/{lang}.html",
    )


def explainer_part(site: SiteBuild, node: Node, lang: str, files: dict[str, bytes], up: str) -> str:
    """Return the explainer of a block; without `strict` a broken one only costs the explainer."""
    if STEPS_FILE not in files:
        return ""
    explainer, problems = parse_explainer(files[STEPS_FILE], site.courses[""]["languages"])
    if explainer is None:
        message = f"{label(site.courses, node)}/{STEPS_FILE}: {'; '.join(problems)}"
        if site.strict:
            raise SystemExit(message)
        print(f"warning: {message}", file=sys.stderr)
        return ""
    return steps_section(explainer, lang, render_line) + steps_script(up)


def pictured(site: SiteBuild, node: Node, lang: str, files: dict[str, bytes], body: str) -> str:
    """Return a lesson with its pictures; without `strict` a broken one only costs the drawing."""
    if PICTURES_FILE not in files:
        return body

    def report(problem: str) -> None:
        message = f"{label(site.courses, node)}/{PICTURES_FILE}: {problem}"
        if site.strict:
            raise SystemExit(message)
        print(f"warning: {message}", file=sys.stderr)

    pictures, problems = parse_pictures(files[PICTURES_FILE], site.courses[""]["languages"])
    if problems:
        report("; ".join(problems))
    return with_pictures(body, pictures, lang, site.program, report)


def warm_up(site: SiteBuild, node: Node, lang: str, up: str) -> tuple[str, list[Question]]:
    """Return the warm-up of a block that deepens another, and its questions.

    A broken quiz of the earlier block is reported at that block's page.
    """
    found = earlier(site.courses, node, lang)
    if found is None:
        return "", []
    files = block_files(site.root, found[0]) or {}
    if QUIZ_FILE not in files:
        return "", []
    quiz, _ = parse_quiz(files[QUIZ_FILE], site.courses[""]["languages"])
    if quiz is None:
        return "", []
    target = found[0]
    course, block = site.courses[target[0]], cast("Block", find_block(site.courses, target))
    placed = Placed(
        quiz,
        progress_key(course, block),
        was_keys(site.courses, target),
        "",
        block_url(site, target, lang),
    )
    link = block_link(site, target, lang, up)
    return warm_section(placed, lang, link, RENDER), warm_questions(quiz)


def exercise_box(site: SiteBuild, node: Node, lang: str, files: dict[str, bytes], up: str) -> str:
    """Return the list of a block's exercises; the script says which of them passed."""
    # `course.py check` knows the exercises of this course's own blocks.
    if node[0]:
        return ""
    course, block = site.courses[""], cast("Block", find_block(site.courses, node))
    found = sorted(exercises(files)[0], key=lambda item: item.number)
    if not found:
        return ""
    say = words("site", lang)
    rows: list[str] = []
    for item in found:
        file = f"blocks/{block['id']}/{item.file}"
        text = files[item.file].decode("utf-8", errors="replace")
        at = re.search(rf"\b(?:def|fn)\s+{item.name}\b", text)
        line = text.count("\n", 0, at.start()) + 1 if at else 1
        shown = html.escape(file)
        name, state = html.escape(item.name), say["exercise_open"]
        # `value`: a number may belong to a task on the page only, and the list would count over it.
        place = f'data-file="{shown}" data-line="{line}"'
        start = f'<li value="{item.number}" data-n="{item.number}" {place}>'
        what = f'<code>{name}</code>: <span class="state">{state}</span>'
        rows.append(f"{start}{what}<br><code>{shown}:{line}</code></li>")
    data = {
        "passed": say["exercise_passed"],
        "failed": say["exercise_failed"],
        "open": say["exercise_open"],
        "vscode": say["open_vscode"],
        "zed": say["open_zed"],
    }
    told = " ".join(f'data-{key}="{html.escape(value)}"' for key, value in data.items())
    # The tool speaks the course's language unless it is told another one.
    flag = "" if lang == course["language"] else f" --lang {lang}"
    how = say["exercise_how"].replace("{command}", f"tools/course.py check {block['id']}/1{flag}")
    return (
        f"<h2>{say['exercises']}</h2>\n"
        f'<div id="exercises" data-block="{html.escape(progress_key(course, block))}"'
        f"{was_data(was_keys(site.courses, node))} {told}>\n"
        f"<p>{sentence_html(how)}</p>\n<ol>{''.join(rows)}</ol>\n</div>\n"
        f'<script src="{up}course_results.js" defer></script>\n'
    )


def done_box(courses: Courses, node: Node, lang: str) -> str:
    """Return the box that marks a block done; the script shows it."""
    block = cast("Block", find_block(courses, node))
    key, was = html.escape(progress_key(courses[node[0]], block)), was_data(was_keys(courses, node))
    return (
        f'<p id="mark-done" data-block="{key}"{was} hidden><label><input type="checkbox">'
        f" {words('site', lang)['done']}</label></p>\n"
    )


def extra_materials(site: SiteBuild, block: Block, lang: str) -> str:
    """Return the materials of a block, or an empty string."""
    numbers = read_numbers(site.root)[0]
    return materials_section(block, lang, numbers, site.courses[""]["languages"])


def closing_lines(site: SiteBuild, node: Node, lang: str, folder: str) -> str:
    """Return what ends a lesson page: the source of a shared text and the way to report."""
    source = site.courses[node[0]]
    block = cast("Block", find_block(site.courses, node))
    note = source_note(source, block, node, lang) if node[0] else ""
    # A shared block is named with its course: the report comes to this one, whose page it is.
    lesson = f"{source['course']}/{block['id']}" if node[0] else block["id"]
    address = f"{folder}/{lang}.html"
    version = block.get("version", 1)
    return note + report_line(site.root, site.courses[""], lesson, version, address)


def write_block_page(
    site: SiteBuild, node: Node, lang: str, files: dict[str, bytes], folder: str
) -> None:
    """Write the page of a block and, beside it, its study pack."""
    course, block = site.courses[""], cast("Block", find_block(site.courses, node))
    say = words("site", lang)
    up = "../" * (folder.count("/") + 1)
    text = files[f"{lang}.md"].decode("utf-8")
    body = render(text, {address: up + target for address, target in site.pages.items()})
    title, close, rest = body.partition("</h1>\n")
    warm, asked = warm_up(site, node, lang, up)
    heading = block["title"].get(lang, block["id"])
    # Both read the plain text, before the page is dressed.
    entry = found_page(heading, f"{folder}/{lang}.html", body)
    site.found.setdefault(lang, []).append(entry)
    site.notes[node, lang] = summary(rest, lang)
    placed = placed_quiz(site, node, lang, files, folder)
    outline = Outline(lang)
    explained = explainer_part(site, node, lang, files, up)
    own = node_of(site.nodes, progress_key(site.courses[node[0]], block))
    need, rest = without_need(rest, lang)
    # The map names what the block needs; the line is for a block that the tree does not show.
    head = title + close + place_lines(site, node, lang, "" if own else need, text)
    top, opens, end = around_parts(site.nodes, own, lang, up)
    body = (know_box(lang) if placed else "") + again_note(site, node, lang, up) + warm
    # The warm-up is a box too.
    lesson = few_boxes(marked_notes(framed_code(rest, lang), lang), 1 if warm else 2)
    lesson = pictured(site, node, lang, files, lesson)
    body += outline.add(lesson) + outline.keep(explained)
    for part in (
        extra_materials(site, block, lang),
        enough_section(site, node, lang, up),
        tasks_section(node[1], files, (lang, course["languages"]), up),
    ):
        body += outline.add(part)
    if placed:
        site.quizzes.setdefault(lang, []).append(placed)
        body += outline.keep(quiz_section(placed, lang, RENDER))
        asked = [*asked, *placed.quiz.questions]
    if asked:
        body += scripts(up, asked)
    source = site.courses[node[0]]
    site.blocks.update([progress_key(source, block), *was_keys(site.courses, node)])
    body += outline.add(
        exercise_box(site, node, lang, files, up)
        + framed_code(study_section(files, lang), lang, "study")
    )
    pack = site_pack(site, node, lang)
    target = inside(site.out, site.out / folder)
    target.mkdir(parents=True, exist_ok=True)
    if pack is not None:
        body += pack_box(pack, node[1], lang)
        _ = inside(target, target / f"pack.{lang}.md").write_text(pack, encoding="utf-8")
    body += done_box(site.courses, node, lang) + outline.keep(opens)
    body += pagers(site, node, lang, up)
    body += outline.add(deeper_section(site, node, lang, up) + see_section(block, lang))
    body += end
    body += closing_lines(site, node, lang, folder)
    sheet = Sheet(
        lang,
        heading,
        folder + "/{lang}.html",
        [other for other in course["languages"] if f"{other}.md" in files],
        (
            "course_around.css",
            *(["course_pictures.css"] if PICTURES_FILE in files else []),
            *(["course_steps.css"] if explained else []),
            *(["course_tasks.css"] if task_files(files) else []),
        ),
    )
    crumbs = (
        f'<nav class="crumbs" aria-label="{html.escape(say["crumbs"])}"><ol>'
        f"<li>{anchor(f'{up}index.{lang}.html', course_title(course, lang))}</li>"
        f'<li aria-current="page">{html.escape(heading)}</li></ol></nav>\n'
    )
    listed = contents(outline.entries, lang)
    body = f'<article class="lesson">\n{crumbs}{head}{top}{listed}{body}</article>\n'
    body = study_links(body, outline.entries, lang)
    _ = inside(target, target / f"{lang}.html").write_text(
        page(site, sheet, body), encoding="utf-8"
    )


def places(site: SiteBuild, node: Node, lang: str) -> list[tuple[str, str, int, list[Node]]]:
    """Return every path that holds a block: its id, its title, the place there and its blocks."""
    found: list[tuple[str, str, int, list[Node]]] = []
    for path in site.courses[""]["paths"]:
        nodes = path_nodes(site.courses, path)
        if node in nodes:
            title = path["title"].get(lang, path["id"])
            found.append((path["id"], title, nodes.index(node), nodes))
    return found


def place_lines(site: SiteBuild, node: Node, lang: str, need: str, text: str) -> str:
    """Return where a block stands in its paths, its time and what it needs (HTML).

    Only the first path shows; the script shows the one that the learner chose on the first page.
    """
    lines = [
        f'<span data-path="{html.escape(name)}"{" hidden" if at else ""}>'
        + html.escape(
            words("site", lang)["place"].format(number=place + 1, all=len(nodes), path=title)
        )
        + "</span>"
        for at, (name, title, place, nodes) in enumerate(places(site, node, lang))
    ]
    block = cast("Block", find_block(site.courses, node))
    languages = site.courses[""]["languages"]
    times = block_times(block, text, lang, read_numbers(site.root)[0], languages)
    minutes = block.get("minutes")
    if times:
        # The three times say more than the one number, which the first page still adds up.
        lines += time_lines(times, lang)
    elif minutes:
        lines.append(f"<span>{duration(minutes, lang)}</span>")
    if need:
        lines.append(f'<span class="need">{need}</span>')
    return f'<p class="facts">{" ".join(lines)}</p>\n' if lines else ""


def pagers(site: SiteBuild, node: Node, lang: str, up: str) -> str:
    """Return the links to the blocks before and after this one, for each path that holds it."""
    say = words("site", lang)
    parts: list[str] = []
    for name, title, place, nodes in places(site, node, lang):
        links = ""
        for side, other in (("previous", place - 1), ("next", place + 1)):
            if 0 <= other < len(nodes):
                link = block_link(site, nodes[other], lang, up)
                links += f'<div class="{side}"><small>{say[side]}</small> {link}</div>'
        if links:
            # The first one shows without a script, also when it is not of the first path.
            path = f'data-path="{html.escape(name)}" aria-label="{html.escape(title)}"'
            hidden = " hidden" if parts else ""
            parts.append(f'<nav class="pager" {path}{hidden}>{links}</nav>\n')
    return "".join(parts)


def block_url(site: SiteBuild, node: Node, lang: str) -> str:
    """Return the page of a block from the root of the site, or its source when it has none.

    Empty for a block of a course that is not public yet.
    """
    if is_closed(site.courses, node):
        return ""
    if not node[0]:
        return f"blocks/{node[1]}/{lang}.html"
    address = text_url(*node, lang)
    return site.pages.get(address, address)


def block_link(site: SiteBuild, node: Node, lang: str, up: str) -> str:
    """Return a link to a block with its title."""
    title = cast("Block", find_block(site.courses, node))["title"].get(lang, node[1])
    url = block_url(site, node, lang)
    return block_anchor(title, url if not url or url.startswith("https:") else up + url, lang)


def link_list(site: SiteBuild, found: list[tuple[Node, str]], lang: str, up: str) -> str:
    """Return a list of blocks, each with a sentence."""
    items: list[str] = []
    for other, text in found:
        items.append(f"<li>{block_link(site, other, lang, up)}: {sentence_html(text)}</li>")
    return f"<ul>{''.join(items)}</ul>\n"


def deeper_section(site: SiteBuild, node: Node, lang: str, up: str) -> str:
    """Return the optional blocks that a block makes useful, with reasons, or an empty string."""
    found = deeper(site.courses, node, lang)
    heading = words("site", lang)["deeper"]
    return f"<h2>{heading}</h2>\n{link_list(site, found, lang, up)}" if found else ""


def enough_section(site: SiteBuild, node: Node, lang: str, up: str) -> str:
    """Return what a block left out on purpose and where it comes, or an empty string."""
    found = later(site.courses, node, lang)
    say = words("site", lang)
    if not found:
        return ""
    return f"<h2>{say['enough']}</h2>\n<p>{say['left_out']}</p>\n{link_list(site, found, lang, up)}"


def again_note(site: SiteBuild, node: Node, lang: str, up: str) -> str:
    """Return where the learner used the topic of a block before, or an empty string."""
    found = earlier(site.courses, node, lang)
    if found is None:
        return ""
    link = block_link(site, found[0], lang, up)
    text = words("site", lang)["again"].format(block=link, adds=sentence_html(found[1]))
    return f"<p>{text}</p>\n"


def head_commit(root: Path) -> str | None:
    """Return the commit that a course is built from.

    None without a repository of its own, or with changes that the commit does not hold.
    """
    top = git_bytes(root, "rev-parse", "--show-toplevel")
    if top is None or Path(top.decode("utf-8").strip()).resolve() != root.resolve():
        return None
    head = git_bytes(root, "rev-parse", "--verify", "HEAD")
    # A user's `status.showUntrackedFiles=no` would hide a file that the commit does not hold.
    if head is None or git_bytes(root, "status", "--porcelain", "--untracked-files=all") != b"":
        return None
    return head.decode("ascii").strip()


def write_tree(site: SiteBuild) -> None:
    """Write the technology tree: tree.json and a page per language."""
    course = site.courses[""]
    tree = tree_data(site.courses, lambda node, lang: block_url(site, node, lang), site.commit)
    text = json.dumps(tree, ensure_ascii=False, indent=2) + "\n"
    _ = (site.out / "tree.json").write_text(text, encoding="utf-8")
    blocks = {
        progress_key(site.courses[node[0]], cast("Block", find_block(site.courses, node))): node
        for node in reversed(closure(site.courses, all_refs(course)))
    }
    for lang in course["languages"]:
        title = words("site", lang)["tree"]
        styles = ("course_tree.css",)
        sheet = Sheet(lang, title, "tree.{lang}.html", course["languages"], styles)
        program = site.program
        picture = atlas_drawing(program, tree, lang) if program else drawing(tree, lang)
        script = '\n<script src="course_tree.js" defer></script>'
        about = {name: about_block(site, node, lang) for name, node in blocks.items()}
        text = page(site, sheet, tree_body(tree, lang, picture, about) + script)
        _ = inside(site.out, site.out / f"tree.{lang}.html").write_text(text, encoding="utf-8")


def write_due(site: SiteBuild) -> int:
    """Write the page of what is due today, in each language that has a quiz; return the count."""
    course = site.courses[""]
    names = [course["course"], *course.get("aliases", [])]
    languages = [lang for lang in course["languages"] if lang in site.quizzes]
    for lang in languages:
        title = words("due", lang)["due"]
        sheet = Sheet(lang, title, "due.{lang}.html", languages)
        body = due_section(site.quizzes[lang], names, sorted(site.blocks), lang, RENDER)
        _ = inside(site.out, site.out / f"due.{lang}.html").write_text(
            page(site, sheet, body), encoding="utf-8"
        )
    return len(languages)


def about_block(site: SiteBuild, node: Node, lang: str) -> About:
    """Return the goal and the time of a block for the panel of the tree."""
    minutes = cast("Block", find_block(site.courses, node)).get("minutes")
    return About(site.notes.get((node, lang), ""), duration(minutes, lang) if minutes else "")


def write_news(site: SiteBuild) -> int:
    """Write the page "What is new" when a block names a change; return the count of the pages."""
    course = site.courses[""]
    if not any(node["changes"] for node in site.nodes):
        return 0
    for lang in course["languages"]:
        title = words("news", lang)["news"]
        styles = ("course_around.css",)
        sheet = Sheet(lang, title, "news.{lang}.html", course["languages"], styles)
        _ = inside(site.out, site.out / f"news.{lang}.html").write_text(
            page(site, sheet, news_body(site.nodes, lang)), encoding="utf-8"
        )
    return len(course["languages"])


def pack_list(site: SiteBuild, lang: str) -> str:
    """Return the packs of the site as a list, in the order of the course."""
    items: list[str] = []
    for node in closure(site.courses, all_refs(site.courses[""])):
        folder = block_url(site, node, lang).rpartition("/")[0]
        file = site.out / folder / f"pack.{lang}.md"
        if node[0] and text_url(*node, lang) not in site.pages:
            continue
        if file.is_file():
            title = cast("Block", find_block(site.courses, node))["title"].get(lang, node[1])
            link = anchor(f"{folder}/pack.{lang}.md", title)
            size = words("site", lang)["size"]
            text = file.read_text(encoding="utf-8")
            shown = size.format(characters=len(text), tokens=estimated_tokens(text))
            items.append(f"<li>{link}: {shown}</li>")
    say = words("site", lang)
    return f"<details><summary>{say['packs']}</summary><ul>{''.join(items)}</ul></details>"


def path_nodes(courses: Courses, path: CoursePath) -> list[Node]:
    """Return the blocks of a path; an unknown one stops the build."""
    nodes: list[Node] = []
    for ref in path["blocks"]:
        node = resolve(courses, "", ref)
        if node is None or find_block(courses, node) is None:
            message = f"path {path['id']}: unknown block {ref}"
            raise SystemExit(message)
        nodes.append(node)
    return nodes


def block_title(courses: Courses, node: Node, lang: str) -> str:
    """Return the title of a block."""
    return cast("Block", find_block(courses, node))["title"].get(lang, node[1])


def card(site: SiteBuild, node: Node, lang: str) -> Card:
    """Return a block as the first page shows it."""
    course, block = site.courses[node[0]], cast("Block", find_block(site.courses, node))
    needs = [resolve(site.courses, node[0], ref) for ref in block["requires"]]
    return Card(
        block_title(site.courses, node, lang),
        block_url(site, node, lang),
        progress_key(course, block),
        was_data(was_keys(site.courses, node)),
        site.notes.get((node, lang), ""),
        [block_title(site.courses, need, lang) for need in needs if need],
        block.get("minutes", 0),
    )


def index_page(site: SiteBuild, lang: str, *, start: bool = False, offline: bool = False) -> str:
    """Return the first page: where to go on, the search, the paths, the tree and the packs.

    `offline` adds the link to the zip; the pages inside the zip do not have it.
    """
    course = site.courses[""]
    title = course_title(course, lang)
    routes = [
        Route(
            path["id"],
            path["title"].get(lang, path["id"]),
            [card(site, node, lang) for node in path_nodes(site.courses, path)],
        )
        for path in course["paths"]
    ]
    home = Home(
        title,
        course.get("description", {}).get(lang, ""),
        routes,
        pack_list(site, lang),
        due=lang in site.quizzes,
        offline=offline,
        news=any(node["changes"] for node in site.nodes),
    )
    sheet = Sheet(lang, title, "index.{lang}.html", course["languages"], ("course_home.css",))
    return page(site, sheet, home_body(home, lang), start=start)


def write_indexes(site: SiteBuild, *, offline: bool = False) -> None:
    """Write the first page of each language and the start page."""
    course = site.courses[""]
    for lang in course["languages"]:
        text = index_page(site, lang, offline=offline)
        _ = inside(site.out, site.out / f"index.{lang}.html").write_text(text, encoding="utf-8")
    first = index_page(site, course["language"], start=True, offline=offline)
    _ = (site.out / "index.html").write_text(first, encoding="utf-8")


def write_blocks(site: SiteBuild, texts: dict[tuple[Node, str], str]) -> int:
    """Write the pages of the shared and the own blocks; return the count of the own ones."""
    languages = site.courses[""]["languages"]
    for node in dict.fromkeys(node for node, _ in texts):
        files = block_files(site.root, node) or {}
        for lang in languages:
            if (node, lang) in texts:
                write_block_page(site, node, lang, files, shared_folder(site.courses, node))
    count = 0
    for block in site.courses[""]["blocks"]:
        files = local_files(site.root, block["id"])
        for lang in languages:
            if f"{lang}.md" in files:
                write_block_page(site, ("", block["id"]), lang, files, f"blocks/{block['id']}")
                count += 1
    return count


def copy_kit(out: Path) -> None:
    """Copy the files of the UI kit; one that is not the released file stops the build."""
    kit = cast("dict[str, dict[str, str]]", json.loads((KIT / "kit.json").read_text("utf-8")))
    out.mkdir()
    for name, digest in kit["files"].items():
        content = (KIT / name).read_bytes()
        if not hmac.compare_digest(hashlib.sha256(content).hexdigest(), digest):
            message = f"{KIT.name}/{name}: not the file of {kit['source']} {kit['tag']}"
            raise SystemExit(message)
        _ = (out / name).write_bytes(content)
    _ = shutil.copyfile(KIT / "LICENSE", out / "LICENSE")


def prepare(root: Path, out: Path, blocks: list[Block]) -> None:
    """Clear the folder of the site and copy the example files, the style and the script."""
    marker = out / ".course-site"
    if out.exists():
        # The folder is cleared, so it must be an empty one or an earlier build.
        if any(out.iterdir()) and not marker.is_file():
            message = f"{out} is not empty and not an earlier site build"
            raise SystemExit(message)
        shutil.rmtree(out)
    hidden = shutil.ignore_patterns("*.md", "__pycache__", "target", ".*")
    pages = left_out(root, list(blocks))
    _ = shutil.copytree(
        root / "blocks",
        out / "blocks",
        ignore=lambda folder, names: set(hidden(folder, names)) | pages(str(folder), names),
    )
    _ = marker.write_text("built by tools/course.py site\n", encoding="utf-8")
    for asset in ASSETS:
        _ = (out / asset).write_bytes(served(Path(__file__).with_name(asset).read_bytes()))
    copy_kit(out / "ui")


def served(content: bytes) -> bytes:
    """Return a script or a style without comments, indents and empty lines."""
    lines = [line.lstrip(b" ") for line in content.splitlines(keepends=True)]
    text = b"".join(line for line in lines if line.strip() and not line.startswith(b"//"))
    # The scripts have no such comments; in a style they stand on lines of their own.
    return re.sub(rb"^\s*/\*.*?\*/\n", b"", text, flags=re.MULTILINE | re.DOTALL)


def build_site(root: Path, out: Path, *, strict: bool = False) -> int:
    """Write the site and return the page count."""
    return build(root, out, strict=strict)[1]


def build(root: Path, out: Path, *, strict: bool = False) -> tuple[SiteBuild, int]:
    """Write the site: index.html per language and one page per block; return it and the page count.

    A shared block whose source cannot be read becomes a link to it; with `strict` that is an error,
    and so is anything that `check` finds in course.yaml and the lock.
    """
    courses = load_all(root)
    course = courses[""]
    problems = catalogue_problems(courses) + repository_problems(root, course) if strict else []
    # A page runs on the course host: one that the check refuses never gets there.
    problems += [p for b in course["blocks"] for p in page_problems(root, b, b["id"])]
    if problems:
        raise SystemExit("\n".join(problems))
    # Before the site is written: its own files must not count as changes.
    commit = head_commit(root)
    prepare(root, out, course["blocks"])
    texts = shared_texts(courses, out, strict=strict)
    reached = closure(courses, all_refs(course))
    wanted = [node for node in reached if node[0] and not is_closed(courses, node)]
    if strict and any((node, lang) not in texts for node in wanted for lang in course["languages"]):
        message = "site: a shared block has no text (see the warnings)"
        raise SystemExit(message)
    shared = {
        text_url(*node, lang): f"{shared_folder(courses, node)}/{lang}.html" for node, lang in texts
    }
    program = atlas(strict=strict)
    site = SiteBuild(
        root, out, courses, shared, strict, {}, set(), commit, {}, {}, set(), [], program
    )
    # In the order of the steps, as in tree.json.
    site.nodes.extend(
        tree_data(courses, lambda node, lang: block_url(site, node, lang), commit)["nodes"]
    )
    site.due.update(due_languages(site, texts))
    pages = len(texts) + write_blocks(site, texts)
    pages += write_due(site)
    write_tree(site)
    pages += write_news(site)
    for lang in course["languages"]:
        listed = blocks_script(site.nodes, lang)
        _ = inside(out, out / f"blocks.{lang}.js").write_text(listed, encoding="utf-8")
        quizzed = quizzed_script(site.quizzes.get(lang, []))
        _ = inside(out, out / f"quizzed.{lang}.js").write_text(quizzed, encoding="utf-8")
        script = search_script(site.found.get(lang, []))
        _ = inside(out, out / f"search.{lang}.js").write_text(script, encoding="utf-8")
    write_indexes(site)
    zip_site(out, course["course"])
    # Again, now with the link to the zip.
    write_indexes(site, offline=True)
    # The index and the tree, per language.
    return site, pages + 2 * len(course["languages"])
