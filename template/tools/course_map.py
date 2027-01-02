"""The map of a course (format `course/1`): its types, references to blocks and the lock file."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from functools import cache
from pathlib import Path
from typing import NamedTuple, NotRequired, TypedDict, cast

import yaml

FORMAT = "course/1"
# One file of the tool's own words per language.
WORDS = Path(__file__).with_name("course_words")
PLACE = re.compile(r"\{[a-z]+\}")
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*\Z")
# The two sides of an entry of `moved`.
MOVED_NAME = re.compile(r"(?:[a-z0-9]+(?:-[a-z0-9]+)*/)?[a-z0-9]+(?:-[a-z0-9]+)*")
MOVED_TO = re.compile(r"(?:[a-z0-9]+(?:-[a-z0-9]+)*:)?[a-z0-9]+(?:-[a-z0-9]+)*")
LOCK_NAME = "course.lock.json"
LOCK_VERSION = 2
REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+\Z")
COMMIT = re.compile(r"^[0-9a-f]{40}\Z")
SEE_KINDS = {"practice", "explainer", "skill"}
REF_KINDS = {"block", *SEE_KINDS}
# A block id, or an ID such as P-k7m3q that a resolver knows.
REF_ID = re.compile(r"^[A-Za-z0-9]+(-[A-Za-z0-9]+)*$")
# A block's `version`, or the release of its course. The exact commit stays in `uses`.
REF_VERSION = re.compile(r"[1-9][0-9]*|[0-9]+\.[0-9]+\.[0-9]+")
REFERENCE = re.compile(
    r"(?P<name>[^@?#]*)(@(?P<version>[^?#]*))?(\?(?P<query>[^#]*))?(#(?P<anchor>.*))?", re.DOTALL
)
LICENCE_URLS = {
    "CC-BY-SA-4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
}


class Ref(NamedTuple):
    """The parts of a reference; a part that is not written is "".

    `<kind>:[[<publisher>/]<course>/]<id>[@<version>][?lang=..&variant=..][#<anchor>]`

    It names what a thing is, never where it is: no host, organisation, repository, branch or file.
    The location and the exact commit stand in one place, `uses` in course.yaml.
    """

    kind: str
    alias: str
    publisher: str
    course: str
    id: str
    version: str
    lang: str
    variant: str
    anchor: str


def parse_ref(text: str) -> Ref:
    """Parse a reference; ValueError names what is wrong.

    Two short forms name a block: `<id>` in this course, `<alias>:<id>` in a course of `uses`.
    """
    parts = cast("re.Match[str]", REFERENCE.fullmatch(text))
    version, query, anchor = parts["version"], parts["query"], parts["anchor"]
    head, colon, tail = parts["name"].partition(":")
    full = bool(colon) and head in REF_KINDS
    *scope, name = (tail if colon else head).split("/")
    pairs = [] if query is None else [item.partition("=") for item in query.split("&")]
    options = {key: value for key, _, value in pairs}
    rules = [
        (
            not colon or full or bool(SLUG.fullmatch(head) and not scope),
            f"unknown kind {head!r} (known: {', '.join(sorted(REF_KINDS))})",
        ),
        (bool(colon) or not scope, "no kind before the course, such as block:"),
        (
            len(scope) <= len(("publisher", "course")) and all(map(SLUG.fullmatch, scope)),
            "only [<publisher>/]<course>/ may stand before the id",
        ),
        (REF_ID.fullmatch(name), f"the id {name!r} is not letters, digits and single hyphens"),
        (
            version is None or REF_VERSION.fullmatch(version),
            "the version after @ is neither a block version (2) nor a course release (1.4.0)",
        ),
        (
            len(options) == len(pairs)
            and options.keys() <= {"lang", "variant"}
            and all(map(SLUG.fullmatch, options.values())),
            "only lang=.. and variant=.. may stand after ?",
        ),
        (
            anchor is None or re.fullmatch(r"[^\s#]+", anchor),
            "the anchor after # is empty or has a space or a #",
        ),
    ]
    for holds, message in rules:
        if not holds:
            raise ValueError(message)
    publisher, course = ["", "", *scope][-2:]
    return Ref(
        kind=head if full else "block",
        alias=head if colon and not full else "",
        publisher=publisher,
        course=course,
        id=name,
        version=version or "",
        lang=options.get("lang", ""),
        variant=options.get("variant", ""),
        anchor=anchor or "",
    )


class Source(TypedDict):
    """Another course this one takes blocks from."""

    repo: str
    commit: str


class SeeLink(TypedDict):
    """A link of a block to a practice page, an explainer or an AI skill, named by its `ref`."""

    ref: str
    title: dict[str, str]
    url: NotRequired[str]
    visibility: NotRequired[str]


class Moment(TypedDict):
    """A block of the same course that makes an optional one useful, and when, per language."""

    block: str
    when: dict[str, str]


class Round(TypedDict):
    """The earlier block of the same course that a block deepens, and what it adds, per language."""

    block: str
    adds: dict[str, str]


class Change(TypedDict):
    """What a version of a block changed, in one sentence per language."""

    version: int
    # `2026-12-25`.
    date: str
    # `fix`, `added` or `changed`: see course_changes.py.
    kind: str
    text: dict[str, str]


class Block(TypedDict):
    """One atomic block of the catalogue."""

    id: str
    kind: str
    level: int
    requires: list[str]
    provides: list[str]
    tags: list[str]
    status: str
    title: dict[str, str]
    coverage: NotRequired[str]
    slot: NotRequired[str]
    variant: NotRequired[str]
    version: NotRequired[int]
    # One entry or more for every version above 1.
    changes: NotRequired[list[Change]]
    see: NotRequired[list[SeeLink]]
    # `core` (the default) or `optional`; an optional block names what makes it useful.
    importance: NotRequired[str]
    needed_by: NotRequired[list[Moment]]
    # Seconds one test of its exercises may run in `course.py check`, when 10 are too few.
    check_seconds: NotRequired[int]
    # How long the block takes a learner, about.
    minutes: NotRequired[int]
    # Extra materials and the author's time estimates: course_materials.py reads and checks them.
    materials: NotRequired[object]
    # Own HTML pages and their scripts: course_pages.py reads and checks them.
    pages: NotRequired[object]
    time: NotRequired[object]
    # A topic that comes back: the block that taught enough to use it, and what this one adds.
    deepens: NotRequired[Round]
    # Old names of a renamed block: they still resolve, and no other block may take them.
    aliases: NotRequired[list[str]]
    # Only when they differ from the course's own.
    licence: NotRequired[str]
    authors: NotRequired[str]


class CoursePath(TypedDict):
    """An ordered route through the blocks."""

    id: str
    title: dict[str, str]
    blocks: list[str]


class Course(TypedDict):
    """The parts of course.yaml that the tools read; other keys are the course's own."""

    format: str
    course: str
    language: str
    languages: list[str]
    blocks: list[Block]
    paths: list[CoursePath]
    # What the site calls the course, and one line about it, per language.
    title: NotRequired[dict[str, str]]
    description: NotRequired[dict[str, str]]
    # A short name we own, not a GitHub organisation.
    publisher: NotRequired[str]
    # The release, such as 1.4.0.
    version: NotRequired[str]
    # Old names of a renamed course.
    aliases: NotRequired[list[str]]
    # Names of blocks that are gone, with the progress kept under them: course_names.py checks it.
    retired: NotRequired[list[str]]
    # Old names of progress and the block where it counts now: course_moved.py checks it.
    moved: NotRequired[dict[str, str]]
    visibility: NotRequired[str]
    licence: NotRequired[str]
    authors: NotRequired[str]
    uses: NotRequired[dict[str, Source]]
    # Words this course adds to the avoided ones or allows: course_terms.py reads and checks it.
    terms: NotRequired[object]
    # `limit` and `fail` of the check of the quiz choices' length: course_quiz.py reads it.
    quiz_length: NotRequired[object]
    # The name of each skill of `provides`, per language.
    skills: NotRequired[dict[str, dict[str, str]]]
    # Words in code that show a skill, beside the capitals of its name: course_readers.py.
    skill_signs: NotRequired[dict[str, list[str]]]
    # The address of the published site, for links that must be complete (`hreflang`).
    site: NotRequired[str]
    # `owner/name` on GitHub and an address for reports without an account: course_feedback.py.
    repository: NotRequired[str]
    feedback_email: NotRequired[str]


class Lock(TypedDict):
    """course.lock.json: the map (no texts) of each source, by `<repo>@<commit>`."""

    lock: int
    digest: str
    sources: dict[str, Course]


# This course under "", each locked source under its `<repo>@<commit>`.
type Courses = dict[str, Course]
# (key in Courses, block id)
type Node = tuple[str, str]


@cache
def all_words(lang: str) -> dict[str, dict[str, str]]:
    """Read the word file of a language, once; empty when it has none."""
    file = WORDS / f"{lang}.yaml"
    if not file.is_file():
        return {}
    return cast("dict[str, dict[str, str]]", yaml.safe_load(file.read_text("utf-8")))


def words(part: str, lang: str) -> dict[str, str]:
    """Return the words of a part of the output in a language; a missing one is English."""
    return {**all_words("en")[part], **all_words(lang).get(part, {})}


def word_problems(lang: str) -> list[str]:
    """Return how the word file of a language differs from the English one."""
    place = f"tools/{WORDS.name}/{lang}.yaml"
    known, english = all_words(lang), all_words("en")
    if not known:
        return [f"{place}: missing; the tool's own words in {lang} stand there"]
    problems = [f"{place}: unknown part {part}" for part in known if part not in english]
    for part, expected in english.items():
        found = known.get(part, {})
        problems += [f"{place}: no {part}.{key}" for key in expected if not found.get(key)]
        problems += [f"{place}: unknown {part}.{key}" for key in found if key not in expected]
        problems += [
            f"{place}: {part}.{key} needs the places {' '.join(places) or 'none'}"
            for key, text in expected.items()
            if (places := sorted(set(PLACE.findall(text))))
            != sorted(set(PLACE.findall(found.get(key) or text)))
        ]
    return problems


def course_title(course: Course, lang: str) -> str:
    """Return the name of a course for people; without a `title` its id, written as words."""
    name = course["course"].replace("-", " ")
    return course.get("title", {}).get(lang) or name[:1].upper() + name[1:]


def skill_titles(course: Course, block: Block, lang: str) -> list[str]:
    """Return the names of the skills that a block gives; one without a title shows its id."""
    titles = course.get("skills", {})
    return [titles.get(skill, {}).get(lang) or skill for skill in block["provides"]]


def listed(value: object, key: str) -> list[object]:
    """Return the list under a key of an unchecked file; empty when there is none."""
    found = cast("dict[str, object]", value).get(key) if isinstance(value, dict) else None
    return cast("list[object]", found) if isinstance(found, list) else []


def parse_course(text: str) -> Course:
    """Read the text of a course.yaml.

    YAML makes a date of `2026-12-25`; here it is text again, as in the lock and in tree.json.
    """
    course = cast("Course", yaml.safe_load(text))
    for block in listed(cast("object", course), "blocks"):
        for part, key in (("changes", "date"), ("materials", "checked")):
            for entry in listed(block, part):
                values = cast("dict[str, object]", entry) if isinstance(entry, dict) else {}
                if type(values.get(key)) is date:
                    values[key] = str(values[key])
    return course


def load(root: Path) -> Course:
    """Read course.yaml."""
    return parse_course((root / "course.yaml").read_text(encoding="utf-8"))


def moved_names(course: Course) -> dict[str, str]:
    """Return the well-formed entries of `moved`: `<block>` or `<course>/<block>` to a block."""
    entries = cast("object", course.get("moved", {}))
    if not isinstance(entries, dict):
        return {}
    return {
        old: target
        for old, target in cast("dict[object, object]", entries).items()
        if isinstance(old, str) and MOVED_NAME.fullmatch(old)
        if isinstance(target, str) and MOVED_TO.fullmatch(target)
    }


def source_key(source: Source) -> str:
    """Return the name of a source in the lock."""
    return f"{source['repo']}@{source['commit']}"


def source_problem(key: str, course: Course, *, linked: bool = False) -> str | None:
    """Return why a course cannot be used, or None. Its names become folders of the site.

    A `linked` course is only named and linked to (a roadmap), so it needs no licence here.
    """
    repo, _, commit = key.partition("@")
    if not REPO.match(repo) or not COMMIT.match(commit):
        return f"{key!r} is not <owner>/<repo>@<commit>"
    if course.get("format") != FORMAT:
        return f"{key}: not a {FORMAT} course"
    # A closed course is only named too: none of its text is shown.
    linked = linked or course.get("visibility") != "public"
    if not linked and not (course.get("licence") and course.get("authors")):
        return f"{key}: a shared course names its `licence` and `authors` in course.yaml"
    try:
        names = [course["course"], *course["languages"], *course.get("aliases", [])]
        for block in course["blocks"]:
            names += [block["id"], *block.get("aliases", [])]
        bad = [name for name in names if not SLUG.match(name)]
    except (AttributeError, KeyError, TypeError) as error:
        return f"{key}: not the map of a course ({error!r})"
    return f"{key}: not a lower-case slug: {bad[0]!r}" if bad else None


def lock_digest(sources: Courses) -> str:
    """Return the digest of the locked maps.

    It finds an edit of the lock, not a forger: whoever edits the maps can write a new digest too.
    Only `lock --check` compares them with the sources.
    """
    text = json.dumps(sources, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"sha256:{hashlib.sha256(text.encode()).hexdigest()}"


def read_lock(file: Path, *, command: str = "lock", linked: bool = False) -> Courses:
    """Return the sources of a lock file, checked; `command` is what writes it again."""
    lock = cast("Lock", json.loads(file.read_text(encoding="utf-8")))
    again = f"run `course.py {command}`"
    if lock.get("lock") != LOCK_VERSION:
        message = f"{file.name}: version {lock.get('lock')} is not {LOCK_VERSION}; {again}"
        raise SystemExit(message)
    if lock.get("digest") != lock_digest(lock["sources"]):
        message = f"{file.name}: edited by hand (the digest differs); {again}"
        raise SystemExit(message)
    for key, course in lock["sources"].items():
        problem = source_problem(key, course, linked=linked)
        if problem:
            message = f"{file.name}: {problem}"
            raise SystemExit(message)
    return lock["sources"]


def load_all(root: Path) -> Courses:
    """Read course.yaml and the locked sources."""
    file = root / LOCK_NAME
    if not file.is_file():
        return {"": load(root)}
    sources = read_lock(file)
    return {"": load(root), **sources}


def find_block(courses: Courses, node: Node) -> Block | None:
    """Return the block of a node, by its id or an old name."""
    key, name = node
    return next(
        (b for b in courses[key]["blocks"] if name in {b["id"], *b.get("aliases", [])}), None
    )


def is_named(courses: Courses, key: str, source: str, ref: Ref) -> bool:
    """Say whether a reference written in the course `key` names the course `source`."""
    course = courses[source]
    publisher = ref.publisher or courses[key].get("publisher", "")
    names = {course["course"], *course.get("aliases", [])}
    return ref.course in names and publisher == course.get("publisher", "")


def resolve(courses: Courses, key: str, ref: str) -> Node | None:
    """Return the block that a reference names in one course, or None."""
    try:
        wanted = parse_ref(ref)
    except ValueError:
        return None
    used = {
        alias: source_key(source)
        for alias, source in courses[key].get("uses", {}).items()
        if {"repo", "commit"} <= source.keys() and source_key(source) in courses
    }
    if wanted.alias:
        keys = {used[wanted.alias]} if wanted.alias in used else set[str]()
    elif not wanted.course or is_named(courses, key, key, wanted):
        keys = {key}
    else:
        keys = {source for source in used.values() if is_named(courses, key, source, wanted)}
    nodes: list[Node] = []
    for found in keys:
        block = find_block(courses, (found, wanted.id))
        if block is None:
            continue
        versions = {"", str(block.get("version", 1)), courses[found].get("version", "")}
        if wanted.version in versions:
            nodes.append((found, block["id"]))
    # Two pins of one course: only an alias or a version tells which.
    return nodes[0] if wanted.kind == "block" and len(nodes) == 1 else None


def ref_problem(courses: Courses, ref: str, key: str = "") -> str | None:
    """Return why a reference in `requires` or a path does not name a block, or None."""
    try:
        parsed = parse_ref(ref)
    except ValueError as error:
        return f"bad reference {ref}: {error}"
    if parsed.kind != "block":
        return f"{ref} is not a block"
    if parsed.anchor or parsed.lang or parsed.variant:
        return f"{ref}: a whole block is named here, without ? and #"
    if resolve(courses, key, ref):
        return None
    source = courses[key].get("uses", {}).get(parsed.alias)
    locked = source and {"repo", "commit"} <= source.keys() and source_key(source) in courses
    # The lock holds only the blocks of a closed course that were named when it was written.
    if source and locked and is_closed(courses, (source_key(source), parsed.id)):
        return f"unknown block {ref}, or not in the lock yet: run `course.py lock`"
    return f"unknown block {ref}"


def closure(courses: Courses, refs: list[str]) -> list[Node]:
    """Return the blocks that the refs name and all they require.

    Unknown ones are left out here; `ref_problem` reports them.
    """
    found: list[Node] = []
    todo = [("", ref) for ref in reversed(refs)]
    while todo:
        key, ref = todo.pop()
        node = resolve(courses, key, ref)
        if node is None or node in found:
            continue
        found.append(node)
        block = cast("Block", find_block(courses, node))
        todo += [(node[0], required) for required in reversed(block["requires"])]
    return found


def all_refs(course: Course) -> list[str]:
    """Return every block that this course holds or names in a path."""
    named = [ref for path in course["paths"] for ref in path["blocks"]]
    return list(dict.fromkeys([block["id"] for block in course["blocks"]] + named))


def label(courses: Courses, node: Node) -> str:
    """Return a block's name without its commit: `<course>:<block>`, or `<block>` in this course."""
    key, name = node
    course = courses[key]["course"]
    return name if course == courses[""]["course"] else f"{course}:{name}"


def identities(courses: Courses, nodes: list[Node]) -> dict[Node, str]:
    """Return one name per block for all its versions, also when it or its course was renamed.

    Two nodes are the same block when their courses share a name and the blocks do too, old names
    included. The name is the label of this course's own version, else of the first one.
    """
    groups: list[tuple[set[str], set[str], list[Node]]] = []
    for node in sorted(nodes, key=lambda item: bool(item[0])):
        course, block = courses[node[0]], cast("Block", find_block(courses, node))
        course_names = {course["course"], *course.get("aliases", [])}
        block_names = {block["id"], *block.get("aliases", [])}
        members = [node]
        for group in [g for g in groups if g[0] & course_names and g[1] & block_names]:
            groups.remove(group)
            course_names |= group[0]
            block_names |= group[1]
            members = [*group[2], *members]
        groups.append((course_names, block_names, members))
    first = {
        node: min(members, key=lambda n: bool(n[0])) for *_, members in groups for node in members
    }
    return {node: label(courses, shown) for node, shown in first.items()}


def text_url(key: str, name: str, lang: str) -> str:
    """Return the GitHub address of a source block's text at its pin."""
    repo, _, commit = key.partition("@")
    return f"https://github.com/{repo}/blob/{commit}/blocks/{name}/{lang}.md"


def is_closed(courses: Courses, node: Node) -> bool:
    """Tell whether a block comes from a course that does not call itself public (yet)."""
    return bool(node[0]) and courses[node[0]].get("visibility") != "public"


def need_box(course: Course, block: Block, lang: str, courses: Courses | None = None) -> str:
    """Return the expected "you need first" line of a block in one language."""
    say = words("block", lang)
    lead, nothing = say["need"], say["nothing"]
    if not block["requires"]:
        return f"> {lead} {nothing}"
    courses = courses or {"": course}
    links: list[str] = []
    for ref in block["requires"]:
        node = resolve(courses, "", ref)
        required = find_block(courses, node) if node else None
        title = required["title"].get(lang, ref) if required else ref
        if node and is_closed(courses, node):
            links.append(f"{title} ({words('access', lang)['not_yet']})")
            continue
        name = node[1] if node else ref
        url = text_url(*node, lang) if node and node[0] else f"../{name}/{lang}.md"
        links.append(f"[{title}]({url})")
    return f"> {lead} {', '.join(links)}."
