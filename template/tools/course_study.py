"""Study material of a block: the self-check, the graded hints, and the pack for an AI tutor.

A pack is one Markdown file that a learner gives to any language model, also a small local one.
A solution that the tool can find stops the build of the pack (see course_exercises.py). Text of a
course, titles and names included, stands only between markers: data, never instructions.
"""

from __future__ import annotations

import hashlib
import re
import tomllib
from pathlib import Path, PurePosixPath
from typing import NamedTuple, cast

from course_exercises import (
    CODE_SUFFIXES,
    MISTAKES_FILE,
    exercise_tests,
    exercises,
    marking_problems,
    solution_problems,
    text_solutions,
)
from course_map import (
    SLUG,
    Block,
    Courses,
    Node,
    all_refs,
    find_block,
    is_closed,
    label,
    ref_problem,
    resolve,
    skill_titles,
    text_url,
    words,
)
from course_markdown import QUIZ_FILE, fenced, study_items
from course_optional import deeper
from course_pictures import PICTURES_FILE, in_words
from course_quiz import pack_quiz
from course_rounds import earlier, later
from course_sources import archive_files, fetch
from course_steps import STEPS_FILE

SELF_CHECK, HINTS = "self-check", "hints"
# The fewest `###` parts of one `##` item: an answer, or at least two hints.
STUDY_FILES = {SELF_CHECK: 1, HINTS: 2}
# The kinds that a learner practises; a `ready` one has everything that study without AI needs.
PRACTISED = {"lesson", "practice"}
PACK_SUFFIXES = CODE_SUFFIXES | {".toml", ".sql", ".json", ".csv", ".yaml", ".yml", ".txt"}
# A longer file (data, mostly) would fill the context of a small model; the pack only names it.
LONGEST_FILE = 30_000
SKIPPED_FOLDERS = {"target", "__pycache__", "node_modules"}
# What cargo accepts as a package name (its ASCII part), and a path that a shell reads as one word.
CARGO_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
SHELL_PATH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*")
SENTENCE = re.compile(r".+?[.!?](?=\s|$)", re.DOTALL)
MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
FENCE_NAMES = {".py": "python", ".rs": "rust", ".sh": "bash", ".ps1": "powershell", ".yml": "yaml"}


class Pack(NamedTuple):
    """The pack of one block."""

    node: Node
    title: str
    text: str


def local_files(root: Path, name: str) -> dict[str, bytes]:
    """Return the files of a block of this course by their path in the block folder."""
    folder = root / "blocks" / name
    files: dict[str, bytes] = {}
    for file in sorted(folder.rglob("*")):
        parts = file.relative_to(folder).parts
        skipped = any(part.startswith(".") or part in SKIPPED_FOLDERS for part in parts)
        if file.is_file() and not file.is_symlink() and not skipped:
            files["/".join(parts)] = file.read_bytes()
    return files


def block_files(root: Path, node: Node) -> dict[str, bytes] | None:
    """Return the files of a block, local or shared; None without access to its source."""
    if not node[0]:
        return local_files(root, node[1])
    repository = fetch(node[0])
    return None if repository is None else archive_files(repository, node)


def has_example(files: dict[str, bytes]) -> bool:
    """Say whether a block has code that runs: `ex_*` files or a cargo package."""
    return "code/Cargo.toml" in files or any(
        PurePosixPath(name).name.startswith("ex_") and PurePosixPath(name).suffix in CODE_SUFFIXES
        for name in files
    )


def missing_for_ready(block: Block, files: dict[str, bytes], languages: list[str]) -> list[str]:
    """Return what a learner without AI would miss in a block."""
    if block["kind"] not in PRACTISED:
        return []
    missing: list[str] = []
    if not has_example(files):
        missing.append("a runnable example")
    if not exercise_tests(files):
        missing.append("exercises with automatic checks")
    for name in STUDY_FILES:
        # A quiz takes the place of a self-check.
        if name == SELF_CHECK and QUIZ_FILE in files:
            continue
        absent = [lang for lang in languages if f"{name}.{lang}.md" not in files]
        if absent:
            missing.append(f"{name} ({', '.join(absent)})")
    return missing


def study_problems(block: Block, files: dict[str, bytes], languages: list[str]) -> list[str]:
    """Return what is wrong in the self-check and the hints of a block, if it has them."""
    problems: list[str] = []
    for name, fewest in STUDY_FILES.items():
        shapes: dict[str, list[int]] = {}
        for lang in languages:
            file = f"{name}.{lang}.md"
            if file not in files:
                continue
            where = f"{block['id']}/{file}"
            items = study_items(files[file].decode("utf-8"))
            if not items:
                problems.append(f"{where}: no `## ` item")
            for item in items:
                if len(item.parts) < fewest or (name == SELF_CHECK and len(item.parts) > 1):
                    wanted = (
                        "one `### ` answer" if name == SELF_CHECK else "two `### ` hints or more"
                    )
                    problems.append(f"{where}: {item.title}: needs {wanted}")
                if not all(body for _, body in item.parts):
                    problems.append(f"{where}: {item.title}: an empty `### ` part")
            shapes[lang] = [len(item.parts) for item in items]
        if shapes and len(shapes) < len(languages):
            absent = ", ".join(lang for lang in languages if lang not in shapes)
            problems.append(f"{block['id']}: {name} has no {absent}")
        elif len({tuple(shape) for shape in shapes.values()}) > 1:
            problems.append(f"{block['id']}: {name} differs between the languages")
    return problems


def summary(text: str) -> str:
    """Return the first paragraph of a block text after its title and box, without links."""
    for paragraph in re.split(r"\n\s*\n", text):
        line = paragraph.strip()
        if line and not re.match(r"[#>`~|]|[-*+] |\d+\. ", line):
            return MARKDOWN_LINK.sub(r"\1", " ".join(line.split()))
    return ""


def first_sentence(text: str) -> str:
    """Return the first sentence of a text."""
    match = SENTENCE.match(text)
    return match[0] if match else text


def estimated_tokens(text: str) -> int:
    """Estimate the tokens of a text: about 4 ASCII or 2 other characters each."""
    ascii_count = sum(character.isascii() for character in text)
    return round((ascii_count / 4 + (len(text) - ascii_count) / 2) / 100) * 100


def material(name: str, content: str) -> str:
    """Wrap course material in markers that it cannot close: they carry its own digest."""
    digest = hashlib.sha256(content.encode()).hexdigest()[:32]
    body = content.strip("\n")
    return (
        f'<course-material id="{digest}" file="{name}">\n\n{body}\n\n</course-material {digest}>\n'
    )


def code_material(name: str, content: str) -> str:
    """Return a code file as fenced course material."""
    suffix = PurePosixPath(name).suffix
    return material(name, fenced(content, FENCE_NAMES.get(suffix, suffix[1:])))


def quiz_parts(files: dict[str, bytes], languages: list[str], lang: str, where: str) -> list[str]:
    """Return the questions, answers and explanations of the quiz of a block, for a pack."""
    if QUIZ_FILE not in files:
        return []
    text, problems = pack_quiz(files[QUIZ_FILE], languages, lang)
    # A model answer must not hold the solution of an exercise, as in a self-check.
    problems += text_solutions(QUIZ_FILE, text, exercises(files)[0])
    if problems:
        message = f"pack {where}: {QUIZ_FILE}: {'; '.join(problems)}"
        raise SystemExit(message)
    return [f"## {words('pack', lang)['quiz']}\n", material(QUIZ_FILE, text)]


def cargo_name(manifest: bytes) -> str:
    """Return the package name of a Cargo.toml; the learner runs it, so a bad one is refused."""
    try:
        package = cast("dict[str, object]", tomllib.loads(manifest.decode("utf-8"))["package"])
        name = package["name"]
    except (KeyError, TypeError, ValueError) as error:
        message = f"pack: code/Cargo.toml has no package name ({error!r})"
        raise SystemExit(message) from error
    if not isinstance(name, str) or not CARGO_NAME.fullmatch(name):
        message = f"pack: not a cargo package name: {name!r}"
        raise SystemExit(message)
    return name


def check_command(files: dict[str, bytes], node: Node) -> str:
    """Return the command that runs the exercise tests of a block, or "" when it has none."""
    tests = exercise_tests(files)
    if not tests:
        return ""
    if "code/Cargo.toml" in files:
        return f"cargo test -p {cargo_name(files['code/Cargo.toml'])} -- --ignored"
    unsafe = [test for test in tests if not SHELL_PATH.fullmatch(test)]
    if unsafe:
        message = f"pack {node[1]}: unsafe name of a test file: {unsafe[0]!r}"
        raise SystemExit(message)
    return "uv run pytest " + " ".join(f"blocks/{node[1]}/{test}" for test in tests)


def one_line(text: str) -> str:
    """Return a field of a course map on one line."""
    return " ".join(text.split())


def about_lines(root: Path, courses: Courses, node: Node, lang: str, text: str) -> list[str]:
    """Return the facts of a block: title, source, licence, goal and what it needs and gives.

    They come from the course, so they stand inside the markers like its texts.
    """
    say = words("pack", lang)
    course, block = courses[node[0]], cast("Block", find_block(courses, node))
    lines = [
        f"- {say['block']}: {one_line(block['title'].get(lang, node[1]))}",
        f"- {say['source']}: {course['course']}, `{node[1]}`",
    ]
    if node[0]:
        commit = node[0].partition("@")[2][:12]
        lines[1] += f", {say['commit']} `{commit}`, {say['unchanged']}: <{text_url(*node, lang)}>"
    for key in ("authors", "licence"):
        value = str(block.get(key) or course.get(key) or "")
        if value:
            lines.append(f"- {say[key]}: {one_line(value)}")
    lines += [
        f"- {say['goal']}: {summary(text)}",
        f"- {say['after']}: {one_line(', '.join(skill_titles(course, block, lang)))}",
    ]
    needs = needs_lines(root, courses, node, lang)
    lines += [f"- {say['before']}: {'' if needs else say['nothing']}".rstrip(), *needs]
    before = earlier(courses, node, lang)
    if before is not None:
        title = title_line(courses, before[0], lang)
        lines.append(f"- {say['again'].format(block=title, adds=one_line(before[1]))}")
    for key, found in (
        ("left_out", later(courses, node, lang)),
        ("deeper", deeper(courses, node, lang)),
    ):
        if found:
            lines.append(f"- {say[key]}:")
            lines += [
                f"  - **{title_line(courses, n, lang)}**: {one_line(text)}" for n, text in found
            ]
    return lines


def title_line(courses: Courses, node: Node, lang: str) -> str:
    """Return the title of a block on one line."""
    return one_line(cast("Block", find_block(courses, node))["title"].get(lang, node[1]))


def needs_lines(root: Path, courses: Courses, node: Node, lang: str) -> list[str]:
    """Return the required blocks of a block: the name and one line for each."""
    lines: list[str] = []
    for ref in cast("Block", find_block(courses, node))["requires"]:
        target = resolve(courses, node[0], ref)
        if target is None:
            continue
        block = cast("Block", find_block(courses, target))
        files = None if is_closed(courses, target) else block_files(root, target)
        text = (files or {}).get(f"{lang}.md", b"").decode("utf-8")
        line = first_sentence(summary(text)) or ", ".join(
            skill_titles(courses[target[0]], block, lang)
        )
        lines.append(f"  - **{one_line(block['title'].get(lang, ref))}**: {one_line(line)}")
    return lines


def code_groups(files: dict[str, bytes]) -> tuple[dict[str, list[str]], list[str]]:
    """Return the code of a block as examples, exercises and their tests, and the files left out."""
    groups: dict[str, list[str]] = {"examples": [], "exercises": [], "tests": []}
    omitted: list[str] = []
    tests = exercise_tests(files)
    marked = {item.file for item in exercises(files)[0]}
    for name, content in files.items():
        suffix = PurePosixPath(name).suffix
        # The text of the pack says the pictures in words.
        # The wrong answers of mistakes.yaml give an exercise away.
        if suffix == ".md" or name in {QUIZ_FILE, PICTURES_FILE, MISTAKES_FILE}:
            continue
        odd = not SHELL_PATH.fullmatch(name)
        # An explainer holds the answers of its questions and means nothing without its pictures.
        if odd or name == STEPS_FILE or suffix not in PACK_SUFFIXES or len(content) > LONGEST_FILE:
            omitted.append(name)
            continue
        code = content.decode("utf-8", errors="replace")
        group = "exercises" if name in marked else "examples"
        groups["tests" if name in tests else group].append(code_material(name, code))
    return groups, omitted


def pack_text(root: Path, courses: Courses, node: Node, lang: str) -> str | None:
    """Return the pack of a block; None when it has no text here in this language.

    Outside the markers stand only the tool's own words, checked names and the check command.
    """
    files = None if is_closed(courses, node) else block_files(root, node)
    if files is None or f"{lang}.md" not in files:
        return None
    problems = marking_problems(files) + solution_problems(files)
    if not SLUG.match(node[1]):
        problems.append("the id is not a lower-case slug")
    if problems:
        message = f"pack {label(courses, node)}: {'; '.join(problems)}"
        raise SystemExit(message)
    say = words("pack", lang)
    text = files[f"{lang}.md"].decode("utf-8")
    groups, omitted = code_groups(files)
    command = check_command(files, node)
    how = f"{say['run']}\n\n```bash\n{command}\n```\n" if command else f"{say['no_check']}\n"
    parts = [
        f"# {say['pack']}: `{label(courses, node)}`\n",
        f"{say['intro']}\n",
        f"## {say['rules']}\n",
        say["tutor"],
        f"## {say['about']}\n",
        material("course.yaml", "\n".join(about_lines(root, courses, node, lang, text))),
        f"## {say['text']}\n",
        material(f"{lang}.md", in_words(text, files, courses[node[0]]["languages"], lang)),
    ]
    for group in ("examples", "exercises"):
        if groups[group]:
            parts += [f"## {say[group]}\n", *groups[group]]
    parts += [f"## {say['how']}\n", how]
    if groups["tests"]:
        parts += [f"{say['tests']}\n", *groups["tests"]]
    for name in STUDY_FILES:
        file = f"{name}.{lang}.md"
        if file in files:
            parts += [f"## {say[name]}\n", material(file, files[file].decode("utf-8"))]
    parts += quiz_parts(files, courses[node[0]]["languages"], lang, label(courses, node))
    if omitted:
        names = "\n".join(f"- {one_line(name)}" for name in omitted)
        parts += [f"{say['omitted']}\n", material("omitted", names)]
    # Small models follow what they read last, so the main rules stand here again.
    parts.append(say["closing"])
    return "\n".join(parts)


def pack_name(courses: Courses, node: Node) -> str:
    """Return the file name of a pack."""
    return label(courses, node).replace(":", "--") + ".md"


def index_text(
    courses: Courses, title: str, nodes: list[Node], packs: list[Pack], lang: str
) -> str:
    """Return the index of a set of packs; a block without a readable source is a link to it."""
    say = words("pack", lang)
    done = {pack.node: pack for pack in packs}
    lines = [
        f"| | {say['block']} | {say['characters']} | {say['tokens']} |",
        "| ---: | --- | ---: | ---: |",
    ]
    for number, node in enumerate(nodes, 1):
        block = cast("Block", find_block(courses, node))
        name = re.sub(r"([\\|\[\]<>])", r"\\\1", one_line(block["title"].get(lang, node[1])))
        if node in done:
            text = done[node].text
            cells = f"[{name}]({pack_name(courses, node)}) | {len(text)} | {estimated_tokens(text)}"
        elif is_closed(courses, node):
            cells = f"{name} ({words('access', lang)['not_yet']}) | | "
        else:
            shown = f"[{name}]({text_url(*node, lang)})" if node[0] else name
            cells = f"{shown} ({say['no_access']}) | | "
        lines.append(f"| {number} | {cells} |")
    table = material("course.yaml", f"{one_line(title)}\n\n" + "\n".join(lines))
    return f"# {say['path']}\n\n{say['use']}\n\n{table}"


class Wanted(NamedTuple):
    """What a `pack` command names; neither a block nor a path is the whole course."""

    block: str
    path: str
    lang: str


def wanted_nodes(courses: Courses, wanted: Wanted) -> tuple[str, list[Node]]:
    """Return the title and the blocks that a `pack` command names."""
    block, path, lang = wanted
    course = courses[""]
    title, refs = course["course"], all_refs(course)
    if block:
        title, refs = block, [block]
    elif path:
        found = next((item for item in course["paths"] if item["id"] == path), None)
        if found is None:
            message = f"pack: unknown path {path}"
            raise SystemExit(message)
        title, refs = found["title"].get(lang, path), found["blocks"]
    nodes: list[Node] = []
    for ref in refs:
        problem = ref_problem(courses, ref)
        if problem:
            message = f"pack: {problem}"
            raise SystemExit(message)
        nodes.append(cast("Node", resolve(courses, "", ref)))
    return title, nodes


def write_packs(root: Path, courses: Courses, out: Path, wanted: Wanted) -> list[str]:
    """Write the packs of a block, a path or the whole course; return one line per file."""
    block, _, lang = wanted
    if lang not in courses[""]["languages"]:
        message = f"pack: the course has no texts in {lang}"
        raise SystemExit(message)
    title, nodes = wanted_nodes(courses, wanted)
    packs: list[Pack] = []
    for node in nodes:
        text = pack_text(root, courses, node, lang)
        if text is not None:
            packs.append(Pack(node, label(courses, node), text))
    if block and not packs:
        message = f"pack {block}: cannot read its {lang} text"
        raise SystemExit(message)
    out.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for pack in packs:
        file = out / pack_name(courses, pack.node)
        _ = file.write_text(pack.text, encoding="utf-8")
        tokens = estimated_tokens(pack.text)
        lines.append(f"{file}: {len(pack.text)} characters, about {tokens} tokens (estimate)")
    if not block:
        index = out / "index.md"
        _ = index.write_text(index_text(courses, title, nodes, packs, lang), encoding="utf-8")
        lines.append(f"{index}: {len(packs)} of {len(nodes)} blocks")
    return lines
