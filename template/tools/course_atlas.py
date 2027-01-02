"""Atlas (evocaslab/atlas), a released program pinned by hash, and its drawing of the tree.

Nobody needs Rust: a site build downloads the release archive for this machine once, compares its
sha256 with `course_atlas.json` and keeps the program in the cache. `COURSE_ATLAS` names another
binary. Without a pinned release, or on a machine it has no archive for, the tool draws by itself.
"""

from __future__ import annotations

import hashlib
import hmac
import html
import http.client
import io
import json
import os
import platform
import re
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict, cast

from course_map import words
from course_optional import OPTIONAL
from course_tree import box_url, ends

if TYPE_CHECKING:
    from http.client import HTTPResponse

    from course_tree import Tree, TreeNode

PIN = Path(__file__).with_name("course_atlas.json")
PROGRAM = "evocaslab-atlas"
# (system, machine) as Python names them -> the target in the name of the archive. The Linux ones
# are static, so they run on every distribution.
TARGETS = {
    ("Linux", "x86_64"): "x86_64-unknown-linux-musl",
    ("Linux", "aarch64"): "aarch64-unknown-linux-musl",
    ("Darwin", "x86_64"): "x86_64-apple-darwin",
    ("Darwin", "arm64"): "aarch64-apple-darwin",
}
LINE_WIDTH = 24
SECONDS = 60
HEAD = re.compile(
    r"<svg data-atlas=\"tree\"([^>]*?) role=\"[a-z]+\" aria-label=\"[^\"]*\"><title>.*?</desc>",
    re.DOTALL,
)
LINE = re.compile(r'<g class="m-edge" data-from="([^"]*)" data-to="([^"]*)">(<path [^>]*>)')
LABEL = re.compile(r'<text x="([0-9.]+)" y="([0-9.]+)"[^>]*>(<tspan .*?</tspan>)</text>', re.DOTALL)
LAST_ROW = re.compile(r'<tspan x="[^"]*" dy="([0-9.]+)">([^<]*)</tspan>$')
BOX = re.compile(r'<g id="t/(b[0-9]+)" [^>]*><a href="([^"]*)">(.*?)</a></g>', re.DOTALL)
RECT = re.compile(r'<rect x="([0-9.]+)" y="([0-9.]+)" width="([0-9.]+)" height="([0-9.]+)"')


class Pin(TypedDict):
    """The file course_atlas.json: a release and the sha256 of its archive per target."""

    source: str
    # Empty: no release that can draw the tree yet.
    version: str
    archives: dict[str, str]


def program_in(archive: bytes, name: str) -> bytes:
    """Return the program from a release archive."""
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        file = tar.extractfile(f"{name}/{PROGRAM}")
        if file is None:
            message = f"{name}: has no {PROGRAM}"
            raise SystemExit(message)
        return file.read()


def download(address: str) -> bytes:
    """Return a release archive."""
    with cast(
        "HTTPResponse",
        urllib.request.urlopen(address, timeout=SECONDS),  # noqa: S310 - https only, see `atlas`
    ) as answer:
        return answer.read()


def atlas(*, strict: bool = False) -> Path | None:
    """Return the Atlas program, or None when the tool has to draw by itself.

    An archive that is not the pinned one always stops the build; no network only with `strict`.
    """
    own = os.environ.get("COURSE_ATLAS")
    if own:
        if not Path(own).is_file():
            message = f"COURSE_ATLAS: no such file: {own}"
            raise SystemExit(message)
        return Path(own).resolve()
    pin = cast("Pin", json.loads(PIN.read_text(encoding="utf-8")))
    target = TARGETS.get((platform.system(), platform.machine()), "")
    digest = pin["archives"].get(target)
    if not pin["version"] or digest is None:
        return None
    cache = os.environ.get("COURSE_CACHE") or str(Path.home() / ".cache" / "course-tool")
    program = Path(cache) / "atlas" / digest / PROGRAM
    if program.is_file():
        return program
    name = f"{PROGRAM}-{target}-v{pin['version']}"
    release = f"https://github.com/{pin['source']}/releases/download/v{pin['version']}"
    try:
        archive = download(f"{release}/{name}.tar.gz")
    except (OSError, http.client.HTTPException) as error:  # a cut download is not an OSError
        message = f"cannot download {name}.tar.gz: {error}"
        if strict:
            raise SystemExit(message) from error
        print(f"warning: {message}; the site is drawn without Atlas", file=sys.stderr)
        return None
    if not hmac.compare_digest(hashlib.sha256(archive).hexdigest(), digest):
        message = f"{name}.tar.gz: not the archive that {PIN.name} pins"
        raise SystemExit(message)
    program.parent.mkdir(parents=True, exist_ok=True)
    # Two builds at once: each writes its own file, and the last rename wins.
    with tempfile.NamedTemporaryFile(dir=program.parent, delete=False) as file:
        _ = file.write(program_in(archive, name))
    Path(file.name).chmod(0o755)
    return Path(file.name).replace(program)


def workspace(tree: Tree, root: Path, lang: str) -> dict[str, TreeNode]:
    """Write a tree as an Atlas workspace; return its blocks by the ids that they have there."""
    boxes = {f"b{number}": node for number, node in enumerate(tree["nodes"], 1)}
    ids = {node["id"]: name for name, node in boxes.items()}

    def write(path: str, value: dict[str, object]) -> None:
        """Write a file; JSON is YAML too, and it quotes every title."""
        file = root / path
        file.parent.mkdir(exist_ok=True)
        _ = file.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    write("atlas.yaml", {"format": "atlas/0", "workspace": "tree"})
    view: dict[str, object] = {"id": "tree", "title": "tree", "direction": "TB"}
    write("views/tree.yaml", {**view, "include": ["kind = component"]})
    for name, node in boxes.items():
        lines = textwrap.wrap(node["title"][lang], LINE_WIDTH)
        optional = node["importance"] == OPTIONAL
        if optional:
            lines.append(words("tree", lang)["note"])
        element: dict[str, object] = {
            "id": name,
            "kind": "component",
            "name": "\n".join(lines),
            # A `terminal` is a pill, a `step` a rectangle: the shape says it, not the colour alone.
            "tags": ["terminal" if optional else "step"],
            "links": [{"kind": "page", "ref": box_url(node, lang)}],
        }
        write(f"elements/{name}.yaml", element)
        solid = [ids[other] for other in node["requires"]]
        useful = [ids[moment["block"]] for moment in node["needed_by"]]
        for start in dict.fromkeys([*solid, *useful]):
            line = f"{start}--opens--{name}"
            # A dashed line: useful, not needed.
            relation: dict[str, object] = {
                "id": line,
                "from": start,
                "to": name,
                "async": start not in solid,
            }
            write(f"relations/{line}.yaml", relation)
    return boxes


def note_apart(label: re.Match[str]) -> str:
    """Return the text of a box with its last row, the word "optional", as a note of its own."""
    x, y, rows = cast("tuple[str, str, str]", label.groups())
    last = LAST_ROW.search(rows)
    if last is None:
        return label[0]
    below = float(y) + float(last[1]) * (rows.count("<tspan ") - 1)
    note = f'<text class="note" x="{x}" y="{below:g}" text-anchor="middle">{last[2]}</text>'
    return label[0].replace(last[0], "") + note


def dress(svg: str, tree: Tree, boxes: dict[str, TreeNode]) -> str:
    """Prepare a picture of Atlas for the page: hidden like our own, with a place for each state.

    The list below the drawing says the same, so assistive technology and the keyboard skip it.
    """
    seen: list[str] = []

    def box(match: re.Match[str]) -> str:
        """Return one box as the script and the style of the site know it."""
        name, address, content = cast("tuple[str, str, str]", match.groups())
        rect = RECT.search(content)
        if rect is None or name not in boxes:
            return match[0]
        x, y, width, height = map(float, cast("tuple[str, ...]", rect.groups()))
        node = boxes[name]
        seen.append(name)
        if node["importance"] == OPTIONAL:
            content = LABEL.sub(note_apart, content)
        # The mark stands in the corner; a pill has none, so there at its end.
        below = height / 2 + 4 if node["importance"] == OPTIONAL else 13
        kind = "" if node["course"] == tree["course"] else " linked"
        kind += " optional" if node["importance"] == OPTIONAL else ""
        return (
            f'<a href="{address}" tabindex="-1" class="box{kind}"'
            f' data-block="{html.escape(node["progress"])}">{content}'
            f'<text class="mark" x="{x + width - 4:g}" y="{y + below:g}"'
            ' text-anchor="end"></text></a>'
        )

    def line(match: re.Match[str]) -> str:
        """Return the start of a line with the names of its blocks; a dashed one is only useful."""
        kind = ' class="useful"' if "stroke-dasharray" in match[3] else ""
        known = match[1] in boxes and match[2] in boxes
        joined = ends(boxes[match[1]], boxes[match[2]]) if known else ""
        return f"<g{kind}{joined}>{match[3]}"

    svg, heads = HEAD.subn(r'<svg aria-hidden="true"\1>', svg, count=1)
    svg = LINE.sub(line, svg)
    svg = BOX.sub(box, svg)
    if not heads or sorted(seen) != sorted(boxes):
        message = "tree: this Atlas draws in a form that the tool does not know"
        raise SystemExit(message)
    return svg


def atlas_drawing(program: Path, tree: Tree, lang: str) -> str:
    """Return the tree as SVG, drawn by Atlas."""
    if not tree["nodes"]:
        return ""
    with tempfile.TemporaryDirectory() as folder:
        boxes = workspace(tree, Path(folder), lang)
        options = ["--format", "svg", "--theme", "light", "--id-prefix", "t", "--links", "page"]
        answer = subprocess.run(  # noqa: S603 - the pinned program, no shell
            [program, "render", "tree", folder, *options],
            capture_output=True,
            check=False,
            encoding="utf-8",
            timeout=SECONDS,
        )
    if answer.returncode:
        message = f"tree: Atlas failed: {answer.stderr.strip()}"
        raise SystemExit(message)
    return dress(answer.stdout, tree, boxes)
