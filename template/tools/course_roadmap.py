"""A roadmap (`roadmap/1`): one goal, its stages, and the blocks of other courses they need.

The file holds no text of a lesson: it names blocks as `<alias>:<block>` of the courses in its
`uses`, pinned like those of a course, with a lock beside it (`<name>.lock.json`). The format is in
`docs/roadmap-format.md` of the course template.
"""

from __future__ import annotations

import html
import io
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import NamedTuple, cast

from course_changes import change_problems, change_text, changes_of, kind_badge, whole
from course_check import SITE, requires_cycle, shared_problems, uses_problems
from course_closed import block_anchor
from course_look import icon
from course_map import (
    FORMAT,
    SLUG,
    Block,
    Course,
    Courses,
    Node,
    closure,
    course_title,
    find_block,
    identities,
    is_closed,
    load_all,
    parse_course,
    read_lock,
    resolve,
    source_problem,
    text_url,
    word_problems,
    words,
)
from course_map import load as load_course
from course_site import (
    SHARED_SUFFIXES,
    Sheet,
    build_site,
    copy_kit,
    inside,
    picker,
    served,
    theme_switch,
)
from course_sources import NoAccessError, fetch, git_bytes, lock_text

ROADMAP_FORMAT = "roadmap/1"
KEYS = {
    "format",
    "roadmap",
    "version",
    "changes",
    "language",
    "languages",
    "title",
    "goal",
    "uses",
    "stages",
}
STAGE_KEYS = {"id", "title", "needs", "optional", "choice", "project"}
CHOICE_KEYS = {"id", "title", "needs"}
# The folder of the courses in the built pages.
COURSES = "courses"
# Example files of a lesson that are copied beside those of a shared block: nothing a browser runs.
EXAMPLE_SUFFIXES = {".md", ".sql", ".dockerignore"}
EXAMPLE_NAMES = {"Dockerfile"}
PAGE = """<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<script src="ui/theme-init.js"></script>
<link rel="stylesheet" href="ui/tokens.css">
<link rel="stylesheet" href="ui/ui.css">
<link rel="stylesheet" href="ui/parts.css">
<link rel="stylesheet" href="course.css">
<script src="ui/ui.js" defer></script>
</head>
<body>
<a class="skip" href="#content">{skip}</a>
<header>
<a class="home" href="index.{lang}.html">{title}</a>
<div id="menu" popover>
{themes}</div>
{picker}<button type="button" class="menu" popovertarget="menu">
<span class="narrow">{menu_icon}<span class="only-read">{menu}</span></span>
<span class="wide">{theme_icon}<span class="only-read">{theme}</span></span>
</button>
</header>
<main id="content">
{body}
</main>
</body>
</html>
"""


class Option(NamedTuple):
    """One way of a choice: a language, say."""

    id: str
    title: dict[str, str]
    needs: list[str]


class Stage(NamedTuple):
    """A step of the way to the goal."""

    id: str
    title: dict[str, str]
    needs: list[str]
    optional: list[str]
    choice: list[Option]
    project: dict[str, str]

    def refs(self) -> list[str]:
        """Return every block that the stage names."""
        chosen = [ref for option in self.choice for ref in option.needs]
        return [*self.needs, *chosen, *self.optional]


class Roadmap(NamedTuple):
    """A roadmap file with its locked courses."""

    id: str
    languages: list[str]
    language: str
    version: int
    stages: list[Stage]
    # The file as written.
    data: dict[str, object]
    # A course without blocks of its own under "", then each locked source.
    courses: Courses


def lock_file(file: Path) -> Path:
    """Return the lock beside a roadmap."""
    return file.with_suffix(".lock.json")


def read_data(file: Path) -> dict[str, object]:
    """Read the YAML of a roadmap."""
    if not file.is_file():
        message = f"roadmap: no file {file}"
        raise SystemExit(message)
    data = cast("object", parse_course(file.read_text(encoding="utf-8")))
    if not isinstance(data, dict):
        message = f"{file.name}: not a roadmap"
        raise SystemExit(message)
    return cast("dict[str, object]", data)


def mapping(value: object) -> dict[str, object]:
    """Return a mapping of an unchecked file; empty for anything else."""
    return cast("dict[str, object]", value) if isinstance(value, dict) else {}


def entries(value: object) -> list[object]:
    """Return a list of an unchecked file; empty for anything else."""
    return cast("list[object]", value) if isinstance(value, list) else []


def line_problems(value: object, where: str, languages: list[str]) -> list[str]:
    """Return the languages in which a text is not one line."""
    texts = mapping(value)
    return [
        f"{where}: no text.{lang}, one line"
        for lang in languages
        if not isinstance(line := texts.get(lang), str) or not line.strip() or "\n" in line.strip()
    ]


def refs_problems(value: object, where: str) -> list[str]:
    """Return what is wrong in a list of block names."""
    found = entries(value)
    named = value is None or (value == found and all(isinstance(ref, str) for ref in found))
    return [] if named else [f"{where}: not a list of <alias>:<block>"]


def unknown_keys(value: dict[str, object], known: set[str], where: str) -> list[str]:
    """Return the keys that the format does not have: a misspelt one would be lost in silence."""
    return [f"{where}: unknown key {key}" for key in value if key not in known]


def option_problems(value: object, where: str, languages: list[str]) -> list[str]:
    """Return what is wrong in the `choice` of a stage."""
    if value is None:
        return []
    options = [mapping(option) for option in entries(value)]
    if len(options) < 2:  # noqa: PLR2004 (one way is no choice)
        return [f"{where}: choice needs two ways or more"]
    problems: list[str] = []
    seen: set[str] = set()
    for option in options:
        name = str(option.get("id", ""))
        here = f"{where}: choice {name}"
        if not SLUG.match(name) or name in seen:
            problems.append(f"{here}: the id is not a lower-case slug of its own")
        seen.add(name)
        problems += unknown_keys(option, CHOICE_KEYS, here)
        problems += line_problems(option.get("title"), f"{here}: title", languages)
        problems += refs_problems(option.get("needs"), f"{here}: needs")
    return problems


def stage_problems(data: dict[str, object], languages: list[str]) -> list[str]:
    """Return what is wrong in the form of the stages."""
    stages = [mapping(stage) for stage in entries(data.get("stages"))]
    if not stages:
        return ["stages: none"]
    problems: list[str] = []
    seen: set[str] = set()
    for stage in stages:
        name = str(stage.get("id", ""))
        where = f"stage {name}"
        if not SLUG.match(name):
            problems.append(f"{where}: the id is not a lower-case slug")
        if name in seen:
            problems.append(f"{where}: duplicate id")
        seen.add(name)
        problems += unknown_keys(stage, STAGE_KEYS, where)
        problems += line_problems(stage.get("title"), f"{where}: title", languages)
        problems += line_problems(stage.get("project"), f"{where}: project", languages)
        problems += refs_problems(stage.get("needs"), f"{where}: needs")
        problems += refs_problems(stage.get("optional"), f"{where}: optional")
        problems += option_problems(stage.get("choice"), where, languages)
    return problems


def form_problems(data: dict[str, object]) -> list[str]:
    """Return what is wrong in the form of the file, before any block is looked up."""
    if data.get("format") != ROADMAP_FORMAT:
        return [f"expected `format: {ROADMAP_FORMAT}`, got {data.get('format')!r}"]
    problems = unknown_keys(data, KEYS, "roadmap")
    languages = [str(lang) for lang in entries(data.get("languages"))]
    if not languages or data.get("language") not in languages:
        return [*problems, "languages: a list that holds `language`"]
    names = [str(data.get("roadmap", "")), *languages]
    problems += [f"{name!r}: not a lower-case slug" for name in names if not SLUG.match(name)]
    problems += [problem for lang in languages for problem in word_problems(lang)]
    problems += line_problems(data.get("title"), "title", languages)
    problems += line_problems(data.get("goal"), "goal", languages)
    if not whole(data.get("version")):
        problems.append("version: a whole number, 1 and up")
    uses = mapping(data.get("uses"))
    if not uses or not all(isinstance(source, dict) for source in uses.values()):
        problems.append("uses: a course per alias, each with `repo` and `commit`")
    return problems + stage_problems(data, languages)


def stages_of(data: dict[str, object]) -> list[Stage]:
    """Return the stages of a file whose form is right."""
    found: list[Stage] = []
    for entry in map(mapping, entries(data.get("stages"))):
        choice = [
            Option(
                str(option["id"]),
                cast("dict[str, str]", option["title"]),
                cast("list[str]", option.get("needs") or []),
            )
            for option in map(mapping, entries(entry.get("choice")))
        ]
        found.append(
            Stage(
                str(entry["id"]),
                cast("dict[str, str]", entry["title"]),
                cast("list[str]", entry.get("needs") or []),
                cast("list[str]", entry.get("optional") or []),
                choice,
                cast("dict[str, str]", entry["project"]),
            )
        )
    return found


def load(file: Path) -> tuple[Roadmap | None, list[str]]:
    """Read a roadmap and its lock; None with the problems when its form or its lock is wrong."""
    data = read_data(file)
    problems = form_problems(data)
    if problems:
        return None, problems
    stages = stages_of(data)
    languages = cast("list[str]", data["languages"])
    # For the code that walks courses, the roadmap is one without blocks of its own.
    own = cast(
        "Course",
        cast(
            "object",
            {
                "format": FORMAT,
                "course": data["roadmap"],
                "language": data["language"],
                "languages": languages,
                "blocks": [],
                "paths": [
                    {"id": "all", "title": {}, "blocks": [r for s in stages for r in s.refs()]}
                ],
                "uses": data["uses"],
            },
        ),
    )
    lock = lock_file(file)
    try:
        sources = read_lock(lock, command="roadmap lock", linked=True) if lock.is_file() else {}
    except SystemExit as error:
        return None, [str(error)]
    roadmap = Roadmap(
        str(data["roadmap"]),
        languages,
        str(data["language"]),
        cast("int", data["version"]),
        stages,
        data,
        {"": own, **sources},
    )
    return roadmap, []


def version_block(roadmap: Roadmap) -> Block:
    """Return the roadmap as far as `version` and `changes` go: they work as those of a block."""
    values: dict[str, object] = {"id": roadmap.id, "version": roadmap.version}
    if "changes" in roadmap.data:
        values["changes"] = roadmap.data["changes"]
    return cast("Block", cast("object", values))


class Walk:
    """The stages in order, with what a learner has on every way when a block comes."""

    def __init__(self, roadmap: Roadmap) -> None:
        """Name every block that the roadmap reaches."""
        self.roadmap: Roadmap = roadmap
        courses = roadmap.courses
        refs = [ref for stage in roadmap.stages for ref in stage.refs()]
        self.names: dict[Node, str] = identities(courses, closure(courses, refs))
        self.had: set[str] = set()
        self.extra: set[str] = set()
        self.problems: list[str] = []

    def name(self, ref: str) -> str | None:
        """Return the name of the block that a reference names, or None."""
        node = resolve(self.roadmap.courses, "", ref)
        return self.names.get(node) if node else None

    def later(self, at: int, needed: str) -> str:
        """Say why a block that another needs is not there yet."""
        for index, stage in enumerate(self.roadmap.stages[at:], at):
            chosen = [ref for option in stage.choice for ref in option.needs]
            if needed in map(self.name, [*stage.needs, *chosen]):
                if index > at:
                    return f"which comes later, in stage {stage.id}"
                if needed in map(self.name, stage.needs):
                    return "which comes after it"
        everywhere = [ref for stage in self.roadmap.stages for ref in stage.refs()]
        chosen = [r for s in self.roadmap.stages for option in s.choice for r in option.needs]
        if needed in map(self.name, chosen):
            return "which not every choice has"
        if needed in map(self.name, everywhere):
            return "which is only optional"
        return "which no stage has"

    def take(self, at: int, ref: str, have: set[str], listed: set[str]) -> str | None:
        """Check one block of stage `at`; return its name.

        `have` is what meets a `requires`, `listed` what the way named before: more, after an
        optional block.
        """
        stage = self.roadmap.stages[at].id
        node = resolve(self.roadmap.courses, "", ref)
        if node is None:
            self.problems.append(f"stage {stage}: unknown block {ref}")
            return None
        name = self.names[node]
        block = cast("Block", find_block(self.roadmap.courses, node))
        for required in block["requires"]:
            target = resolve(self.roadmap.courses, node[0], required)
            if target and (needed := self.names[target]) not in have:
                why = self.later(at, needed)
                self.problems.append(f"stage {stage}: {name} needs {needed}, {why}")
        if name in listed:
            self.problems.append(f"stage {stage}: {name} is listed twice")
        return name

    def take_all(self, at: int, refs: list[str], have: set[str]) -> set[str]:
        """Check needed blocks in their order; return what a learner has after them."""
        have = set(have)
        for ref in refs:
            name = self.take(at, ref, have, have | self.extra)
            if name:
                have.add(name)
        return have

    def run(self) -> list[str]:
        """Check every stage; a choice gives to later stages what all its ways have.

        An optional block may be skipped, so it meets no `requires`, not of another optional one.
        """
        for at, stage in enumerate(self.roadmap.stages):
            self.had = self.take_all(at, stage.needs, self.had)
            ways = [self.take_all(at, option.needs, self.had) for option in stage.choice]
            if ways:
                self.had = set[str].intersection(*ways)
            for ref in stage.optional:
                name = self.take(at, ref, self.had, self.had | self.extra)
                if name:
                    self.extra.add(name)
        return self.problems


def roadmap_problems(roadmap: Roadmap) -> list[str]:
    """Return what is wrong in a roadmap whose form is right."""
    courses = roadmap.courses
    problems = uses_problems(courses)
    changed = cast(
        "Course",
        cast("object", {"blocks": [version_block(roadmap)], "languages": roadmap.languages}),
    )
    problems += change_problems(changed)
    names: dict[str, str] = {}
    for alias, source in courses[""].get("uses", {}).items():
        key = f"{source.get('repo')}@{source.get('commit')}"
        if key not in courses:
            continue
        name = courses[key]["course"]
        if names.setdefault(name, alias) != alias:
            problems.append(f"uses {alias}: the course {name} is already used as {names[name]}")
        problems += [
            f"{name}: has no texts in {lang}"
            for lang in roadmap.languages
            if lang not in courses[key]["languages"]
        ]
    problems += shared_problems(courses)
    cycle = requires_cycle(courses)
    if cycle:
        problems.append(f"cyclic requires: {' -> '.join(cycle)}")
    return problems + Walk(roadmap).run()


def check(file: Path) -> list[str]:
    """Return what `check` refuses in a roadmap; it reads only the file and its lock."""
    roadmap, problems = load(file)
    return problems if roadmap is None else roadmap_problems(roadmap)


def pins(file: Path) -> str:
    """Return the text of the lock for the pins of a roadmap."""
    return lock_text(cast("Course", cast("object", read_data(file))), linked=True)


def write_lock(file: Path) -> None:
    """Write the lock of a roadmap."""
    _ = lock_file(file).write_text(pins(file), encoding="utf-8")


def lock_is_current(file: Path) -> bool:
    """Compare the lock of a roadmap with its courses at their pins."""
    lock = lock_file(file)
    return lock.is_file() and lock.read_text(encoding="utf-8") == pins(file)


def export(key: str, target: Path) -> None:
    """Write what the site of a course is built from, as it is at its pin.

    No hidden files and no links; of a block only its texts and example files of known types, so no
    page or script of another repository runs beside the roadmap.
    """
    repository = fetch(key)
    archive = repository and git_bytes(repository, "archive", "--format=tar", key.partition("@")[2])
    if not archive:
        message = f"cannot read {key}: no access to the repository"
        raise NoAccessError(message)
    refused: list[str] = []
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar:
            path = PurePosixPath(member.name)
            wanted = member.name in {"course.yaml", "course.lock.json"} or path.parts[0] == "blocks"
            content = tar.extractfile(member) if wanted and member.isreg() else None
            if content is None or any(part.startswith(".") for part in path.parts):
                continue
            suffixes = SHARED_SUFFIXES | EXAMPLE_SUFFIXES
            allowed = path.suffix.lower() in suffixes or path.name in EXAMPLE_NAMES
            if path.parts[0] == "blocks" and not allowed:
                refused.append(member.name)
                continue
            file = inside(target, target / path)
            file.parent.mkdir(parents=True, exist_ok=True)
            _ = file.write_bytes(content.read())
    if refused:
        repo = key.partition("@")[0]
        print(f"warning: {repo}: file type not copied: {', '.join(refused)}", file=sys.stderr)
    (target / "blocks").mkdir(parents=True, exist_ok=True)


def pinned_problems(key: str, root: Path, named: set[str]) -> list[str]:
    """Return why an exported course is not built: its values reach pages, its lock fetches.

    The lock beside the roadmap does not vouch for what stands in the repository at the pin.
    """
    course = load_course(root)
    if not isinstance(cast("object", course), dict):
        return [f"{key}: course.yaml is not the map of a course"]
    problem = source_problem(key, course, linked=True)
    if problem:
        return [problem]
    if course.get("visibility") != "public":
        repo, _, commit = key.partition("@")
        return [f"{repo}: the lock says public, its course.yaml at {commit[:12]} does not"]
    languages = cast("object", course.get("languages"))
    if not isinstance(languages, list) or course.get("language") not in languages:
        return [f"{key}: `language` is not one of its `languages`"]
    problems = [f"{key}: {found}" for lang in course["languages"] for found in word_problems(lang)]
    site = cast("object", course.get("site"))
    if site is not None and not (isinstance(site, str) and SITE.fullmatch(site)):
        problems.append(f"{key}: site is not https://<host>/<path>/: {site!r}")
    # A course may show blocks only of repositories that the roadmap itself names.
    repo = key.partition("@")[0]
    used = dict.fromkeys(source.partition("@")[0] for source in load_all(root) if source)
    problems += [
        f"{repo}: its course.lock.json uses {other}, which the roadmap does not name in `uses`"
        for other in used
        if other not in named
    ]
    return problems


class Pages(NamedTuple):
    """One built roadmap: where each block leads."""

    roadmap: Roadmap
    out: Path
    # Each course as its own course.yaml says, by its key in `courses`: the lock keeps no title.
    titled: dict[str, Course]

    def block(self, ref: str, lang: str) -> str:
        """Return a block of a stage as a list item, with its links."""
        say = words("roadmap", lang)
        courses = self.roadmap.courses
        node = cast("Node", resolve(courses, "", ref))
        block = cast("Block", find_block(courses, node))
        course = courses[node[0]]["course"]
        if is_closed(courses, node):
            shown = html.escape(course_title(courses[node[0]], lang))
            name = block["title"].get(lang, node[1])
            return f"<li>{block_anchor(name, '', lang)} <small>{shown}</small></li>"
        folder = f"{COURSES}/{course}"
        title = html.escape(block["title"].get(lang, node[1]))
        address = f"{folder}/blocks/{node[1]}/{lang}.html"
        tree = f"{folder}/tree.{lang}.html#block-{node[1]}"
        links = [f'<a href="{tree}">{say["tree"]}<span class="only-read">: {title}</span></a>']
        written = self.out / address
        # A block without a page (no text in this language) is read at its source.
        text = written.read_text(encoding="utf-8") if written.is_file() else ""
        if not text:
            address = html.escape(text_url(*node, lang))
        if '<section id="quiz"' in text:
            name = f'<span class="only-read">: {title}</span>'
            links.append(f'<a href="{address}#quiz">{say["quiz"]}{name}</a>')
        shown = html.escape(course_title(self.titled[node[0]], lang))
        return (
            f'<li><a href="{address}">{title}</a> <small>{shown} · {" · ".join(links)}</small></li>'
        )

    def listed(self, refs: list[str], lang: str) -> str:
        """Return the blocks of one list, in the order of study."""
        return f"<ol>{''.join(self.block(ref, lang) for ref in refs)}</ol>\n" if refs else ""

    def stage(self, number: int, stage: Stage, lang: str) -> str:
        """Return one stage as a card."""
        say = words("roadmap", lang)
        heading = say["stage"].format(number=number, title=stage.title[lang])
        parts = [
            f'<section class="ui-card" id="stage-{stage.id}">\n<h2>{html.escape(heading)}</h2>\n',
            self.listed(stage.needs, lang),
        ]
        if stage.choice:
            parts.append(f"<p><strong>{say['choose']}</strong></p>\n")
            for option in stage.choice:
                parts.append(f"<h3>{html.escape(option.title[lang])}</h3>\n")
                parts.append(self.listed(option.needs, lang))
        if stage.optional:
            parts.append(f"<h3>{say['optional']}</h3>\n{self.listed(stage.optional, lang)}")
        project = html.escape(stage.project[lang])
        parts.append(f"<p><strong>{say['project']}</strong> {project}</p>\n</section>\n")
        return "".join(parts)

    def history(self, lang: str) -> str:
        """Return the versions of the roadmap, closed at first."""
        say = words("roadmap", lang)
        version = words("news", lang)["version"]
        items = "".join(
            (
                f"<li><strong>{version.format(number=change['version'])}</strong>"
                f' <time datetime="{change["date"]}">{change["date"]}</time>'
                f" {kind_badge(change['kind'], lang)}<br>{change_text(change, lang)}</li>"
            )
            for change in changes_of(version_block(self.roadmap))
        )
        if not items:
            return ""
        return f"<details><summary>{say['history']}</summary>\n<ul>{items}</ul></details>\n"

    def page(self, lang: str, address: str) -> str:
        """Return the roadmap in one language."""
        roadmap = self.roadmap
        say, site = words("roadmap", lang), words("site", lang)
        title = html.escape(cast("dict[str, str]", roadmap.data["title"])[lang])
        goal = html.escape(cast("dict[str, str]", roadmap.data["goal"])[lang])
        version = words("news", lang)["version"].format(number=roadmap.version)
        stages = "".join(self.stage(n, s, lang) for n, s in enumerate(roadmap.stages, 1))
        body = (
            f"<h1>{title}</h1>\n<p><strong>{say['goal']}</strong> {goal}</p>\n"
            f"<p><small>{version}</small></p>\n<p>{say['start']}</p>\n"
            f"<p>{say['progress']}</p>\n{stages}{self.history(lang)}"
        )
        sheet = Sheet(lang, title, address, roadmap.languages)
        return PAGE.format(
            lang=lang,
            title=title,
            skip=site["skip"],
            themes=theme_switch(lang),
            picker=picker(sheet),
            menu_icon=icon("menu"),
            menu=html.escape(site["menu"]),
            theme_icon=icon("theme"),
            theme=html.escape(site["theme"]),
            body=body,
        )


def prepare(out: Path) -> None:
    """Clear the folder of the pages and copy the style."""
    marker = out / ".course-site"
    if out.exists():
        if any(out.iterdir()) and not marker.is_file():
            message = f"{out} is not empty and not an earlier site build"
            raise SystemExit(message)
        shutil.rmtree(out)
    out.mkdir(parents=True)
    _ = marker.write_text("built by tools/course.py roadmap site\n", encoding="utf-8")
    style = Path(__file__).with_name("course.css").read_bytes()
    _ = (out / "course.css").write_bytes(served(style))
    copy_kit(out / "ui")


def build(file: Path, out: Path, *, strict: bool = False) -> int:
    """Write the roadmap and the site of each public course it names; return their count.

    The folder may go to any web server, so a course that is not declared public is only named, as
    in a course that uses it. A roadmap that `check` refuses is not built.
    """
    roadmap, problems = load(file)
    problems = problems if roadmap is None else roadmap_problems(roadmap)
    if roadmap is None or problems:
        raise SystemExit("\n".join(problems))
    refs = [ref for stage in roadmap.stages for ref in stage.refs()]
    nodes = [cast("Node", resolve(roadmap.courses, "", ref)) for ref in refs]
    keys = dict.fromkeys(node[0] for node in nodes if not is_closed(roadmap.courses, node))
    for key in dict.fromkeys(node[0] for node in nodes if is_closed(roadmap.courses, node)):
        name = roadmap.courses[key]["course"]
        print(f"warning: {name} is not declared public: only named", file=sys.stderr)
    uses = cast("dict[str, dict[str, str]]", roadmap.data["uses"])
    named = {source["repo"] for source in uses.values()}
    titled: dict[str, Course] = {}
    with tempfile.TemporaryDirectory(prefix="course-roadmap-") as folder:
        roots = {key: Path(folder) / str(number) for number, key in enumerate(keys)}
        # Every course is checked before anything is written.
        for key, root in roots.items():
            export(key, root)
        problems = [p for key, root in roots.items() for p in pinned_problems(key, root, named)]
        if problems:
            raise SystemExit("\n".join(problems))
        prepare(out)
        for key, root in roots.items():
            target = out / COURSES / roadmap.courses[key]["course"]
            _ = build_site(root, target, strict=strict)
            titled[key] = load_course(root)
    pages = Pages(roadmap, out, titled)
    for lang in roadmap.languages:
        text = pages.page(lang, "index.{lang}.html")
        _ = inside(out, out / f"index.{lang}.html").write_text(text, encoding="utf-8")
    first = pages.page(roadmap.language, "index.{lang}.html")
    _ = (out / "index.html").write_text(first, encoding="utf-8")
    return len(keys)
