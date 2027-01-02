"""What `check` refuses in course.yaml, its lock and the block folders."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, cast

from course_architecture import architecture
from course_atlas import atlas
from course_changes import change_problems
from course_exercises import marking_problems, solution_problems
from course_feedback import public_problems, repository_problems
from course_front import front_warnings
from course_map import (
    COMMIT,
    FORMAT,
    LOCK_NAME,
    REF_KINDS,
    REPO,
    SEE_KINDS,
    SLUG,
    Block,
    Course,
    Courses,
    all_refs,
    all_words,
    closure,
    find_block,
    identities,
    is_closed,
    label,
    load_all,
    need_box,
    parse_ref,
    ref_problem,
    resolve,
    word_problems,
)
from course_markdown import QUIZ_FILE
from course_materials import materials_problems, read_numbers, untimed
from course_names import name_problems
from course_optional import mark_problems, order_problems
from course_pages import page_problems, unnamed
from course_pictures import PICTURES_FILE, drawing_problems, picture_problems
from course_quiz import LengthCheck, length_check, quiz_problems, quiz_warnings
from course_readable import readable_problems
from course_readers import reader_warnings
from course_rounds import gap_warnings, later, round_problems
from course_simple import simple_problems, simple_warnings
from course_steps import steps_problems
from course_study import local_files, missing_for_ready, study_problems
from course_tasks import task_problems
from course_teaching import teaching_warnings, trial_findings
from course_terms import term_problems
from course_translations import translation_problems

if TYPE_CHECKING:
    from pathlib import Path

KINDS = {"lesson", "practice", "setup", "reference"}
STATUSES = {"stub", "draft", "ready"}
COVERAGE = {"covered", "partial", "missing"}
# Seconds a block may ask for one test of its exercises.
LONGEST_CHECK = 600
SOURCE_SUFFIXES = {".md", ".py", ".rs", ".toml", ".txt", ".sh", ".ps1"}
FOREIGN_REF = re.compile(r"\.\./([a-z0-9-]+)/([^)\s]*)")
# The address of a published site; pages are named below it, so it ends with a slash.
SITE = re.compile(r"https://[A-Za-z0-9.-]+/(?:[A-Za-z0-9._~-]+/)*")
VISIBILITIES = {"public", "private"}
# Text licence of a course -> text licences of the blocks it may show. Stricter than the licences
# ask (a collection may mix them), so that one licence line is true for the whole site.
LICENCE_MIX = {
    "CC0-1.0": {"CC0-1.0"},
    "CC-BY-4.0": {"CC0-1.0", "CC-BY-4.0"},
    "CC-BY-SA-4.0": {"CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0"},
}


def requires_cycle(courses: Courses) -> list[str]:
    """Return one cycle of `requires` as block labels (the first repeated at the end), or [].

    A block counts as the same one at every commit and under its old names, so a loop back to an
    older version of this course is found.
    """
    graph: dict[str, list[str]] = {}
    nodes = closure(courses, all_refs(courses[""]))
    names = identities(courses, nodes)
    for node in nodes:
        block = cast("Block", find_block(courses, node))
        targets = [resolve(courses, node[0], ref) for ref in block["requires"]]
        graph.setdefault(names[node], []).extend(
            names[target] for target in targets if target is not None
        )
    done: set[str] = set()

    def visit(node: str, trail: list[str]) -> list[str]:
        if node in trail:
            return [*trail[trail.index(node) :], node]
        if node in done or node not in graph:
            return []
        for following in graph[node]:
            found = visit(following, [*trail, node])
            if found:
                return found
        done.add(node)
        return []

    for start in graph:
        found = visit(start, [])
        if found:
            return found
    return []


def uses_problems(courses: Courses) -> list[str]:
    """Return what is wrong with the pins of this course and of its sources, and with the lock."""
    problems: list[str] = []
    seen: set[str] = set()
    names: dict[str, str] = {}
    todo = [""]
    while todo:
        key = todo.pop()
        course = courses[key]
        where = f"{course['course']}: " if key else ""
        for alias, source in course.get("uses", {}).items():
            repo, commit = source.get("repo", ""), str(source.get("commit", ""))
            if not SLUG.match(alias) or alias in REF_KINDS:
                why = "the name of a kind" if alias in REF_KINDS else "not a lower-case slug"
                problems.append(f"{where}uses {alias}: the alias is {why}")
            if not REPO.match(repo):
                problems.append(f"{where}uses {alias}: repo is not <owner>/<name>: {repo!r}")
                continue
            if not COMMIT.match(commit):
                problems.append(
                    f"{where}uses {alias}: no pinned commit (all 40 characters), got {commit!r}"
                )
                continue
            target = f"{repo}@{commit}"
            if target not in courses:
                problems.append(
                    f"{where}uses {alias}: {LOCK_NAME} has no {target}; run `course.py lock`"
                )
                continue
            name = courses[target]["course"]
            if names.setdefault(name, repo) != repo:
                problems.append(f"{repo} and {names[name]} are both named {name}")
            if target not in seen:
                seen.add(target)
                todo.append(target)
    problems += [
        f"{LOCK_NAME} holds {key}, which nothing uses" for key in courses if key and key not in seen
    ]
    return problems


def path_problems(courses: Courses) -> list[str]:
    """Return unknown blocks, missing languages and mixed versions in the paths."""
    course = courses[""]
    problems = [
        f"path {path['id']}: {problem}"
        for path in course["paths"]
        for ref in path["blocks"]
        if (problem := ref_problem(courses, ref))
    ]
    for path in course["paths"]:
        commits: dict[str, set[str]] = {}
        for node, shown in identities(courses, closure(courses, path["blocks"])).items():
            commit = node[0].partition("@")[2] or "this repo"
            commits.setdefault(shown, set()).add(commit)
        problems += [
            f"path {path['id']}: {name} at two commits: {', '.join(sorted(c[:12] for c in found))}"
            for name, found in commits.items()
            if len(found) > 1
        ]
    for key in dict.fromkeys(node[0] for node in closure(courses, all_refs(course)) if node[0]):
        missing = [lang for lang in course["languages"] if lang not in courses[key]["languages"]]
        problems += [f"{courses[key]['course']}: has no texts in {lang}" for lang in missing]
    return problems


def licence_problems(courses: Courses) -> list[str]:
    """Return the texts whose licence does not fit the licence of this course, and unnamed ones."""
    course = courses[""]
    own = course.get("licence")
    if course.get("uses") and not (own and course.get("authors")):
        return ["course.yaml: a course that uses shared blocks names its `licence` and `authors`"]
    if own is None:
        return []
    if own not in LICENCE_MIX:
        return [f"course.yaml: unknown licence {own} (known: {', '.join(sorted(LICENCE_MIX))})"]
    problems: list[str] = []
    for node in closure(courses, all_refs(course)):
        if is_closed(courses, node):
            continue
        block = cast("Block", find_block(courses, node))
        licence = block.get("licence") or courses[node[0]].get("licence", "")
        if licence not in LICENCE_MIX[own]:
            problems.append(f"{label(courses, node)}: a {licence} text in a {own} course")
    return problems


def see_problems(course: Course, block: Block, shown: str) -> list[str]:
    """Return what is wrong with the `see` links of a block that this course shows as `shown`."""
    problems: list[str] = []
    for link in block.get("see", []):
        name, visibility = link["ref"], link.get("visibility", "private")
        url = link.get("url", "")
        found: list[str] = []
        try:
            if parse_ref(name).kind not in SEE_KINDS:
                found.append(f"{name} is not one of: {', '.join(sorted(SEE_KINDS))}")
        except ValueError as error:
            found.append(f"bad reference {name}: {error}")
        if visibility not in VISIBILITIES:
            found.append(f"{name}: unknown visibility {visibility}")
        elif visibility == "public" and not url:
            found.append(f"public {name} has no url")
        elif visibility == "private" and course.get("visibility") == "public":
            found.append(f"a public course links the private {name}")
        if url and not url.startswith("https://"):
            found.append(f"{name}: the url is not https")
        found += [
            f"{name}: no title.{lang}"
            for lang in course["languages"]
            if not link["title"].get(lang)
        ]
        problems += [f"{shown}: see: {text}" for text in found]
    return problems


def shared_problems(courses: Courses) -> list[str]:
    """Return what is wrong in the shared blocks that this course reaches."""
    problems: list[str] = []
    for node in closure(courses, all_refs(courses[""])):
        if not node[0]:
            continue
        block = cast("Block", find_block(courses, node))
        name = label(courses, node)
        problems += [
            f"{name}: requires: {problem}"
            for ref in block["requires"]
            if (problem := ref_problem(courses, ref, node[0]))
        ]
        problems += see_problems(courses[""], block, name) + minutes_problems(block, name)
        problems += materials_problems(block, name, courses[""]["languages"])
    return problems


def minutes_problems(block: Block, name: str) -> list[str]:
    """Return what is wrong in the time of a block."""
    minutes = cast("object", block.get("minutes", 1))
    if isinstance(minutes, int) and not isinstance(minutes, bool) and minutes > 0:
        return []
    return [f"{name}: minutes is not a whole number above 0: {minutes!r}"]


def limit_problems(block: Block, name: str) -> list[str]:
    """Return what is wrong in the time limit of a block's exercises."""
    seconds = cast("object", block.get("check_seconds", 1))
    if isinstance(seconds, int) and not isinstance(seconds, bool) and 0 < seconds <= LONGEST_CHECK:
        return []
    return [f"{name}: check_seconds is not a whole number from 1 to {LONGEST_CHECK}: {seconds!r}"]


def block_problems(courses: Courses) -> list[str]:
    """Return what is wrong in the block entries of course.yaml."""
    course = courses[""]
    problems: list[str] = []
    ids = [i for block in course["blocks"] for i in [block["id"], *block.get("aliases", [])]]
    problems += [
        f"{i}: duplicate block id or old name" for i in sorted({i for i in ids if ids.count(i) > 1})
    ]
    places: dict[tuple[str, str], str] = {}
    for block in course["blocks"]:
        name = block["id"]
        if not SLUG.match(name):
            problems.append(f"{name}: the id is not a lower-case slug")
        if block["kind"] not in KINDS:
            problems.append(f"{name}: unknown kind {block['kind']}")
        if block["status"] not in STATUSES:
            problems.append(f"{name}: unknown status {block['status']}")
        if not block["provides"]:
            problems.append(f"{name}: provides nothing")
        if block.get("version", 1) < 1:
            problems.append(f"{name}: version starts at 1")
        problems += [
            f"{name}: requires: {problem}"
            for ref in block["requires"]
            if (problem := ref_problem(courses, ref))
        ]
        problems += see_problems(course, block, name)
        problems += materials_problems(block, name, course["languages"])
        place = (block.get("slot", name), block.get("variant", ""))
        if place in places:
            problems.append(f"{name}: same slot and variant as {places[place]}")
        places[place] = name
    return problems


def shown_problems(course: Course) -> list[str]:
    """Return what is wrong in the optional keys that only the site shows."""
    problems: list[str] = []
    for key in ("title", "description"):
        if key not in course:
            continue
        texts = cast("object", course.get(key))
        if not isinstance(texts, dict):
            problems.append(f"course.yaml: {key} is not a text per language")
            continue
        found = cast("dict[str, object]", texts)
        for lang in course["languages"]:
            text = found.get(lang, "-")
            if not isinstance(text, str) or not text.strip() or "\n" in text.strip():
                problems.append(f"course.yaml: {key} has no line of text in {lang}")
    for block in course["blocks"]:
        problems += minutes_problems(block, block["id"])
        problems += limit_problems(block, block["id"])
    return problems


def untranslated(course: Course) -> list[str]:
    """Return the texts of the first page that a language of the course does not have yet."""
    return [
        f"course.yaml: {key} has no {lang}: the first page does without it"
        for key in ("title", "description")
        for lang in course["languages"]
        if isinstance(texts := cast("object", course.get(key)), dict) and lang not in texts
    ]


def catalogue_problems(courses: Courses) -> list[str]:
    """Return what is wrong in course.yaml and its lock, without the block folders."""
    course = courses[""]
    problems = uses_problems(courses)
    if course.get("visibility", "private") not in VISIBILITIES:
        problems.append(f"course.yaml: unknown visibility {course.get('visibility')}")
    names = [course["course"], *course["languages"], *course.get("aliases", [])]
    if "publisher" in course:
        names.append(course["publisher"])
    problems += [f"course.yaml: {n}: not a lower-case slug" for n in names if not SLUG.match(n)]
    if course.get("format") != FORMAT:
        problems.append(f"course.yaml: expected `format: {FORMAT}`, got {course.get('format')!r}")
    if "site" in course and not SITE.fullmatch(course["site"]):
        problems.append(f"course.yaml: site is not https://<host>/<path>/: {course['site']!r}")
    problems += [problem for lang in course["languages"] for problem in word_problems(lang)]
    problems += block_problems(courses) + shared_problems(courses) + licence_problems(courses)
    problems += change_problems(course)
    problems += mark_problems(courses) + round_problems(courses) + shown_problems(course)
    problems += public_problems(course)
    cycle = requires_cycle(courses)
    if cycle:
        problems.append(f"cyclic requires: {' -> '.join(cycle)}")
    return problems + path_problems(courses) + order_problems(courses)[0]


def foreign_references(root: Path, courses: Courses, block: Block) -> list[str]:
    """Return references into another block's files, except the text of a required block."""
    course = courses[""]
    required = {resolve(courses, "", ref) for ref in block["requires"]}
    texts = {f"{lang}.md" for lang in course["languages"]}
    bad: list[str] = []
    for file in sorted((root / "blocks" / block["id"]).rglob("*")):
        if not file.is_file() or file.suffix not in SOURCE_SUFFIXES or "target" in file.parts:
            continue
        for match in FOREIGN_REF.finditer(file.read_text(encoding="utf-8")):
            other, target = cast("tuple[str, str]", match.groups())
            if other == block["id"] or (("", other) in required and target in texts):
                continue
            bad.append(f"{block['id']}: refers to {other}/{target}")
    return bad


def coverage_problems(root: Path, block: Block) -> list[str]:
    """Return how the examples of a block disagree with its `coverage` and tests."""
    folder = root / "blocks" / block["id"]
    examples = sorted(folder.glob("ex_*.py"))
    problems = [
        f"{block['id']}: {example.name} has no test"
        for example in examples
        if not (folder / f"test_{example.name}").is_file()
    ]
    coverage = block.get("coverage")
    if coverage is None:
        return problems
    has_code = bool(examples) or (folder / "code" / "Cargo.toml").is_file()
    if coverage not in COVERAGE:
        problems.append(f"{block['id']}: unknown coverage {coverage}")
    elif coverage == "missing" and has_code:
        problems.append(f"{block['id']}: coverage is missing, but it has examples")
    elif coverage != "missing" and not has_code:
        problems.append(f"{block['id']}: coverage is {coverage}, but it has no example")
    return problems


def skill_problems(course: Course) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) about the names of the skills in `provides`.

    A course that names no skill yet gets one warning; one that names some names them all.
    """
    given = dict.fromkeys(skill for block in course["blocks"] for skill in block["provides"])
    named = course.get("skills")
    if named is None:
        text = "course.yaml: no `skills`: learners see ids such as "
        return [], [text + next(iter(given))] if given else []
    errors = [
        f"skill {skill}: no title in {lang}"
        for skill in given
        for lang in course["languages"]
        if not named.get(skill, {}).get(lang)
    ]
    return errors + [f"skill {skill}: no block provides it" for skill in named - given.keys()], []


def file_problems(root: Path, courses: Courses) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) about the block folders."""
    course = courses[""]
    errors, warnings = translation_problems(root, course)
    warnings += untranslated(course)
    listed = {block["id"] for block in course["blocks"]}
    on_disk = {path.name for path in (root / "blocks").iterdir() if path.is_dir()}
    errors += [f"{name}: folder is not in course.yaml" for name in sorted(on_disk - listed)]
    errors += [f"{name}: no folder in blocks/" for name in sorted(listed - on_disk)]
    used = {resolve(courses, "", ref) for path in course["paths"] for ref in path["blocks"]}
    for block in course["blocks"]:
        if block["id"] not in on_disk:
            continue
        for lang in course["languages"]:
            file = root / "blocks" / block["id"] / f"{lang}.md"
            missing = errors if ("", block["id"]) in used else warnings
            if not block["title"].get(lang):
                missing.append(f"{block['id']}: no title.{lang}")
            if not file.is_file():
                missing.append(f"{block['id']}: no {lang}.md")
                continue
            lines = file.read_text(encoding="utf-8").split("\n")
            if not lines[0].startswith("# "):
                errors.append(f"{block['id']}/{lang}.md: no title line")
            # line 0 is the title, line 1 is blank, line 2 is the box
            if all_words(lang) and lines[2:3] != [need_box(course, block, lang, courses)]:
                errors.append(f"{block['id']}/{lang}.md: stale 'you need first' box")
        errors += foreign_references(root, courses, block)
        errors += coverage_problems(root, block)
        errors += page_problems(root, block, block["id"])
        warnings += unnamed(root, block, block["id"])
        files = local_files(root, block["id"])
        errors += simple_problems(block["id"], files, course["languages"])
        warnings += simple_warnings(block["id"], files, course["languages"])
        errors += study_problems(block, files, course["languages"])
        errors += quiz_problems(block["id"], files, course["languages"])
        errors += task_problems(block["id"], files, course["languages"])
        warnings += quiz_warnings(block["id"], files, course["languages"])
        errors += steps_problems(block["id"], files, course["languages"])
        errors += picture_problems(block["id"], files, course["languages"])
        if QUIZ_FILE not in files:
            lack = f"it has no {QUIZ_FILE}: nothing recalls it in between"
            warnings += [
                f"{block['id']}: {label(courses, node)} deepens it, but {lack}"
                for node, _ in later(courses, ("", block["id"]), "")
            ]
        errors += [f"{block['id']}: {problem}" for problem in marking_problems(files)]
        # A learner solves the exercises in a copy of the course: no error here, but no pack either.
        warnings += [f"{block['id']}: {problem}" for problem in solution_problems(files)]
        lacks = missing_for_ready(block, files, course["languages"])
        if lacks and block["status"] in {"draft", "ready"}:
            place = errors if block["status"] == "ready" else warnings
            place.append(
                f"{block['id']}: not ready for study without AI, it lacks: {'; '.join(lacks)}"
            )
    return errors, warnings


def time_problems(root: Path, courses: Courses) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) about materials without a time.

    A shared block cannot be edited here, so it only warns; `just materials` counts its pages too.
    """
    languages = courses[""]["languages"]
    numbers, errors = read_numbers(root)
    for block in courses[""]["blocks"]:
        errors += untimed(block, block["id"], numbers, languages)
    warnings: list[str] = []
    for node in closure(courses, all_refs(courses[""])):
        if node[0]:
            block = cast("Block", find_block(courses, node))
            warnings += untimed(block, label(courses, node), numbers, languages)
    return errors, warnings


def undrawn(root: Path, course: Course) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) of drawing the pictures; without any it needs no Atlas."""
    found = [
        (block["id"], local_files(root, block["id"]))
        for block in course["blocks"]
        if (root / "blocks" / block["id"] / PICTURES_FILE).is_file()
    ]
    if not found:
        return [], []
    program = atlas()
    if program is None:
        return [], [
            f"{name}/{PICTURES_FILE}: not drawn, there is no Atlas here" for name, _ in found
        ]
    languages = course["languages"]
    drawn = [drawing_problems(name, files, languages, program) for name, files in found]
    return [problem for problems in drawn for problem in problems], []


def quiz_lengths(root: Path, course: Course) -> LengthCheck:
    """Return what the lengths of the quiz choices give away, over the course's own blocks."""
    quizzes = [
        (block["id"], local_files(root, block["id"]))
        for block in course["blocks"]
        if (root / "blocks" / block["id"] / QUIZ_FILE).is_file()
    ]
    return length_check(quizzes, course["languages"], course.get("quiz_length"))


def check(root: Path) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) of the whole course."""
    courses = load_all(root)
    lengths = quiz_lengths(root, courses[""])
    unreadable, to_run = readable_problems(root, courses[""])
    errors, warnings = file_problems(root, courses)
    unnamed, nameless = skill_problems(courses[""])
    refused, avoided = term_problems(root, courses[""])
    failed, undrawable = undrawn(root, courses[""])
    stale, uncompared = architecture(root, compare=True)
    order = order_problems(courses)[1] + gap_warnings(courses)
    timeless, waiting = time_problems(root, courses)
    untried, unlisted = trial_findings(root, courses[""])
    return (
        catalogue_problems(courses)
        + name_problems(root, courses)
        + repository_problems(root, courses[""])
        + unnamed
        + errors
        + timeless
        + refused
        + failed
        + stale
        + unreadable
        + untried
        + lengths.errors,
        order
        + nameless
        + warnings
        + reader_warnings(root, courses)
        + front_warnings(root, courses[""])
        + waiting
        + avoided
        + to_run
        + undrawable
        + uncompared
        + unlisted
        + teaching_warnings(root, courses[""])
        + lengths.warnings,
    )
