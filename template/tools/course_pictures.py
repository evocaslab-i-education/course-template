"""`blocks/<id>/pictures.yaml` (format `pictures/1`): small models that Atlas draws into a lesson.

The text asks for a picture with a link on a line of its own:
`[How a commit travels](pictures.yaml#push)`. The words in the brackets are its caption. On the site
the link becomes the picture and the same thing in words; without Atlas only the words. Where the
reader has to act, use an explainer.
"""

from __future__ import annotations

import html
import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, cast

import yaml
from course_atlas import SECONDS
from course_map import words
from course_markdown import FENCE
from course_quiz import entry, identifier, listed, repeated, texts, twice_keys

if TYPE_CHECKING:
    from collections.abc import Callable

PICTURES_FILE = "pictures.yaml"
FORMAT = "pictures/1"
FILE_KEYS = {"format", "pictures"}
PICTURE_KEYS = {"id", "words", "direction", "elements", "relations"}
# The keys keep the names that Atlas gives them.
ELEMENT_KEYS = {"id", "name", "shape", "parent", "icon"}
RELATION_KEYS = {"from", "to", "label", "async", "kind"}
SHAPES = ("step", "state", "terminal", "decision", "note")
DIRECTIONS = ("TB", "LR")
# A line to a refusal or an error: red, and thicker, so the colour is never the only sign.
KINDS = ("", "bad")
FEWEST_ELEMENTS = 2
# Atlas writes text of 13 pixels. A phone of 390 pixels has 358 for a picture: at this width
# its text is still 12.
MOST_WIDTH = 385
# A wide screen has room for larger text.
LARGER = 1.2

# `readable` points a link at the words for readers on GitHub: the same picture.
TARGET = r"pictures(?:\.yaml|-[a-z]+\.md)"
ASKED = re.compile(rf"\[([^\[\]]+)\]\({TARGET}#([a-z0-9-]+)\)[ \t\r]*")
MENTION = re.compile(rf"\]\({TARGET}")
# The site has turned a link to a `.md` file into its `.html` by then.
SHOWN = re.compile(
    rf"""<p><a href="(?:{TARGET}|pictures-[a-z]+\.html)#([a-z0-9-]+)">(.*?)</a></p>""", re.DOTALL
)
HEAD = re.compile(
    r"""<svg\s[^>]*?viewBox="0\s0\s([0-9.]+)\s([0-9.]+)"[^>]*>
    (?:<title[^>]*>.*?</title>)?(?:<desc[^>]*>.*?</desc>)?""",
    re.DOTALL | re.VERBOSE,
)


class Element(NamedTuple):
    """A box, or a frame around the boxes that name it as their parent."""

    id: str
    name: dict[str, str]
    shape: str
    parent: str
    icon: str


class Relation(NamedTuple):
    """An arrow."""

    start: str
    end: str
    label: dict[str, str]
    dashed: bool
    kind: str


class Picture(NamedTuple):
    """One picture of a block."""

    id: str
    # What the picture shows, in words: for a screen reader, a pack and a build without Atlas.
    words: dict[str, str]
    direction: str
    elements: list[Element]
    relations: list[Relation]


def one_of(
    values: dict[str, object], key: str, known: tuple[str, ...], where: str, problems: list[str]
) -> str:
    """Return a word from a list; the first one when the key is left out."""
    value = values.get(key, known[0])
    if value in known:
        return cast("str", value)
    problems.append(f"{where}: unknown {key} {value} (known: {', '.join(known)})")
    return known[0]


def word(values: dict[str, object], key: str, where: str, problems: list[str]) -> str:
    """Return a plain word that may be left out."""
    value = values.get(key, "")
    if isinstance(value, str):
        return value
    problems.append(f"{where}: {key} is not a text")
    return ""


def parse_element(value: object, place: str, languages: list[str], problems: list[str]) -> Element:
    """Read a box."""
    values = entry(value, place, ELEMENT_KEYS, problems)
    name = values.get("id")
    where = f"{place.partition(': ')[0]}: {name}" if isinstance(name, str) else place
    return Element(
        identifier(values, where, problems),
        texts(values, "name", where, languages, problems),
        one_of(values, "shape", SHAPES, where, problems),
        word(values, "parent", where, problems),
        word(values, "icon", where, problems),
    )


def parse_relation(
    value: object, where: str, languages: list[str], problems: list[str]
) -> Relation:
    """Read an arrow."""
    values = entry(value, where, RELATION_KEYS, problems)
    dashed = values.get("async", False)
    if not isinstance(dashed, bool):
        problems.append(f"{where}: async is true or false")
    return Relation(
        word(values, "from", where, problems),
        word(values, "to", where, problems),
        texts(values, "label", where, languages, problems) if "label" in values else {},
        dashed is True,
        one_of(values, "kind", KINDS, where, problems),
    )


def frame_problems(elements: list[Element], where: str) -> list[str]:
    """Return what is wrong with the frames: an unknown one, or a frame inside a frame."""
    parents = {one.id: one.parent for one in elements}
    problems: list[str] = []
    for one in elements:
        if one.parent and one.parent not in parents:
            problems.append(f"{where}: {one.id} stands in {one.parent}, which the picture lacks")
        elif one.parent and parents[one.parent]:
            problems.append(f"{where}: {one.parent} is a frame inside a frame")
    return problems


def parse_picture(value: object, place: str, languages: list[str], problems: list[str]) -> Picture:
    """Read one picture."""
    values = entry(value, place, PICTURE_KEYS, problems)
    name = values.get("id")
    where = name if isinstance(name, str) else place
    elements = [
        parse_element(item, f"{where}: element {at}", languages, problems)
        for at, item in enumerate(listed(values.get("elements")), 1)
    ]
    relations = [
        parse_relation(item, f"{where}: relation {at}", languages, problems)
        for at, item in enumerate(listed(values.get("relations")), 1)
    ]
    if len(elements) < FEWEST_ELEMENTS:
        problems.append(f"{where}: fewer than {FEWEST_ELEMENTS} elements")
    if not relations:
        problems.append(f"{where}: no relations")
    ids = [one.id for one in elements]
    problems += [f"{where}: two elements have the id {twice}" for twice in repeated(ids)]
    problems += frame_problems(elements, where)
    problems += [
        f"{where}: relation {at}: no element {end or '(empty)'}"
        for at, line in enumerate(relations, 1)
        for end in (line.start, line.end)
        if end not in ids
    ]
    pairs = [f"{line.start} to {line.end}" for line in relations]
    problems += [f"{where}: two relations go from {twice}" for twice in repeated(pairs)]
    linked = {end for line in relations for end in (line.start, line.end)}
    linked |= {one.parent for one in elements}
    problems += [f"{where}: nothing leads to or from {one}" for one in ids if one not in linked]
    return Picture(
        identifier(values, where, problems),
        texts(values, "words", where, languages, problems),
        one_of(values, "direction", DIRECTIONS, where, problems),
        elements,
        relations,
    )


def parse_pictures(content: bytes, languages: list[str]) -> tuple[dict[str, Picture], list[str]]:
    """Read a file of pictures; return them by id, or none of them with what is wrong."""
    try:
        document = content.decode("utf-8")
        loaded = cast("object", yaml.safe_load(document))
        twice = twice_keys(yaml.compose(document, yaml.SafeLoader))
    # ValueError: also an impossible date, and text that is not UTF-8.
    except (ValueError, yaml.YAMLError, RecursionError) as error:
        return {}, [f"not YAML: {' '.join(str(error).split())}"]
    problems = [f"{key} stands twice" for key in twice]
    values = entry(loaded, "file", FILE_KEYS, problems)
    if values.get("format") != FORMAT:
        return {}, [f"expected `format: {FORMAT}`, got {values.get('format')!r}"]
    pictures = [
        parse_picture(item, f"picture {at}", languages, problems)
        for at, item in enumerate(listed(values.get("pictures")), 1)
    ]
    if not pictures:
        problems.append("no pictures")
    ids = [picture.id for picture in pictures]
    problems += [f"two pictures have the id {twice}" for twice in repeated(ids)]
    return ({} if problems else {picture.id: picture for picture in pictures}), problems


def asked(text: str) -> tuple[list[str], list[str]]:
    """Return the ids of the pictures that a text asks for, and the lines that ask wrongly."""
    ids: list[str] = []
    wrong: list[str] = []
    fence = ""
    lines = ["", *text.split("\n"), ""]
    for at, line in enumerate(lines):
        mark = FENCE.match(line)
        if mark and not fence:
            fence = mark[1]
        elif mark and mark[1].startswith(fence) and not line.strip(" `~"):
            fence = ""
        if fence or not MENTION.search(line):
            continue
        found = ASKED.fullmatch(line)
        if found and not lines[at - 1].strip() and not lines[at + 1].strip():
            ids.append(found[2])
        else:
            wrong.append(line.strip())
    return ids, wrong


def picture_problems(name: str, files: dict[str, bytes], languages: list[str]) -> list[str]:
    """Return what is wrong in the pictures of a block and in the texts that ask for them."""
    problems: list[str] = []
    known: dict[str, Picture] | None = None
    if PICTURES_FILE in files:
        known, found = parse_pictures(files[PICTURES_FILE], languages)
        problems += [f"{name}/{PICTURES_FILE}: {problem}" for problem in found]
        # A broken file says nothing about which pictures a text may ask for.
        known = None if found else known
    broken = bool(problems)
    for lang in languages:
        if f"{lang}.md" not in files:
            continue
        where = f"{name}/{lang}.md"
        ids, wrong = asked(files[f"{lang}.md"].decode("utf-8"))
        problems += [
            f"{where}: `[caption]({PICTURES_FILE}#id)` needs a line of its own: {line}"
            for line in wrong
        ]
        if broken:
            continue
        shown = known or {}
        problems += [
            f"{where}: no picture {one} in {PICTURES_FILE}" for one in ids if one not in shown
        ]
        problems += [f"{where}: shows the picture {one} twice" for one in repeated(ids)]
        problems += [f"{where}: does not show the picture {one}" for one in shown if one not in ids]
    return problems


def write_model(picture: Picture, root: Path, lang: str) -> None:
    """Write a picture as an Atlas workspace; JSON is YAML too, and it quotes every text."""

    def write(path: str, value: dict[str, object]) -> None:
        file = root / path
        file.parent.mkdir(exist_ok=True)
        _ = file.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    # Atlas reads its files by name, and the first one stands on the left: the number keeps the
    # order of the author.
    ids = {one.id: f"e{at:02}.{one.id}" for at, one in enumerate(picture.elements, 1)}
    write("atlas.yaml", {"format": "atlas/0", "workspace": "picture"})
    view: dict[str, object] = {
        "id": "picture",
        "title": "picture",
        # Only this style draws frames, and it allows a circle without an end (push, then fetch).
        "style": "state",
        "direction": picture.direction,
        "include": ["kind = component"],
    }
    write("views/picture.yaml", view)
    for one in picture.elements:
        element: dict[str, object] = {
            "id": ids[one.id],
            "kind": "component",
            "name": one.name[lang],
            "tags": [one.shape],
        }
        element |= {"parent": ids[one.parent]} if one.parent else {}
        element |= {"icon": one.icon} if one.icon else {}
        write(f"elements/{ids[one.id]}.yaml", element)
    for line in picture.relations:
        name = f"{ids[line.start]}--to--{ids[line.end]}"
        relation: dict[str, object] = {
            "id": name,
            "from": ids[line.start],
            "to": ids[line.end],
            "async": line.dashed,
        }
        relation |= {"label": line.label[lang]} if line.label else {}
        relation |= {"kind": line.kind} if line.kind else {}
        write(f"relations/{name}.yaml", relation)


def drawn(program: Path, picture: Picture, lang: str) -> tuple[str, str]:
    """Return a picture as SVG, or an empty text and why it cannot stand on a page."""
    name = f"p-{picture.id}"
    with tempfile.TemporaryDirectory() as folder:
        write_model(picture, Path(folder), lang)
        options = ["--format", "svg", "--theme", "light", "--lang", lang, "--id-prefix", name]
        try:
            answer = subprocess.run(  # noqa: S603 - the pinned program, no shell
                [program, "render", "picture", folder, *options],
                capture_output=True,
                check=False,
                encoding="utf-8",
                timeout=SECONDS,
            )
        except subprocess.TimeoutExpired:
            return "", f"{picture.id}: Atlas took more than {SECONDS} seconds"
    if answer.returncode:
        # Its messages name files of the temporary folder: the names of the elements are in them.
        return "", f"{picture.id}: Atlas refuses it: {' '.join(answer.stderr.split())}"
    head = HEAD.search(answer.stdout)
    if head is None:
        return "", f"{picture.id}: this Atlas draws in a form that the tool does not know"
    width, height = float(head[1]), float(head[2])
    if width > MOST_WIDTH:
        return "", (
            f"{picture.id}: {width:g} pixels wide in {lang}, a phone has room for {MOST_WIDTH}:"
            " shorter names, or fewer boxes side by side"
        )
    svg = (
        f'<svg data-atlas="{name}" viewBox="0 0 {width:g} {height:g}" width="{width * LARGER:g}"'
        f' height="{height * LARGER:g}" role="img" aria-labelledby="{name}-caption"'
        f' aria-describedby="{name}-words">'
    )
    # The boxes are buttons for the script of Atlas, which the page does not have.
    inside = answer.stdout[head.end() :].replace(' role="button" tabindex="0"', "")
    return svg + inside.strip(), ""


def drawing_problems(
    name: str, files: dict[str, bytes], languages: list[str], program: Path
) -> list[str]:
    """Return why Atlas cannot draw the pictures of a block for a page; a broken file has none."""
    if PICTURES_FILE not in files:
        return []
    pictures, _ = parse_pictures(files[PICTURES_FILE], languages)
    found = [drawn(program, one, lang)[1] for one in pictures.values() for lang in languages]
    return [f"{name}/{PICTURES_FILE}: {problem}" for problem in dict.fromkeys(found) if problem]


def figure(picture: Picture, caption: str, svg: str, lang: str) -> str:
    """Return a picture with its caption (HTML) and its words; without a drawing only the words."""
    name = f"p-{picture.id}"
    said = f'<p id="{name}-words">{html.escape(picture.words[lang].strip())}</p>'
    if svg:
        summary = html.escape(words("pictures", lang)["words"])
        said = f"<details><summary>{summary}</summary>\n{said}</details>"
    return (
        f'<figure class="picture">\n{svg}\n'
        f'<figcaption id="{name}-caption">{caption}</figcaption>\n{said}\n</figure>'
    )


def with_pictures(
    body: str,
    pictures: dict[str, Picture],
    lang: str,
    program: Path | None,
    report: Callable[[str], None],
) -> str:
    """Put the pictures of a block into its page; an unknown one leaves its caption."""

    def place(match: re.Match[str]) -> str:
        picture = pictures.get(match[1])
        if picture is None or lang not in picture.words:
            report(f"no picture {match[1]} in {lang}")
            return f"<p>{match[2]}</p>"
        svg, problem = drawn(program, picture, lang) if program else ("", "")
        if problem:
            report(problem)
        return figure(picture, match[2], svg, lang)

    return SHOWN.sub(place, body)


def in_words(text: str, files: dict[str, bytes], languages: list[str], lang: str) -> str:
    """Return a text with each picture said in words: a study pack has no pictures."""
    if PICTURES_FILE not in files:
        return text
    pictures, _ = parse_pictures(files[PICTURES_FILE], languages)

    def say(match: re.Match[str]) -> str:
        picture = pictures.get(match[2])
        said = " ".join(picture.words[lang].split()) if picture and lang in picture.words else ""
        return f"{match[1]}. {said}" if said else match[0]

    # Whole lines only, as `asked` reads them.
    return re.sub(rf"^{ASKED.pattern}$", say, text, flags=re.MULTILINE)
