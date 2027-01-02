"""The own HTML pages of a block, such as an explainer or a cheat sheet, named in `pages`.

The site and the LMS run them on the course host, so a block carries only the `.html` and `.js`
files that it names, each a plain file of its own folder. A page keeps its code in named `.js`
files (the LMS runs no inline script) and takes nothing from another host. The reading of a
script for network calls finds mistakes, not an author who hides one: the policy of the host is
what stops a request.
"""

import re
from collections.abc import Callable
from pathlib import Path
from typing import cast

SCRIPTED = {".html", ".htm", ".js", ".mjs"}
NAME = re.compile(r"[\w-]+(?:\.[\w-]+)*\.(?:html|js)")
# Calls that send or load, and an address of another host written as a text.
NETWORK = re.compile(
    r"""
    \bfetch\s*\( | \bsendBeacon\b | \bimportScripts\b | \bimport\s*\( | ^\s*import\b
    | \bserviceWorker\b
    | \bnew\s+(?:XMLHttpRequest|WebSocket|WebTransport|EventSource|RTCPeerConnection)\b
    | \bnew\s+(?:Worker|SharedWorker|Image)\b
    | ["'`](?:(?:https?|wss?):)?//\w
    """,
    re.MULTILINE | re.VERBOSE,
)
TAG = re.compile(r"<[a-zA-Z](?:[^>\"']|\"[^\"]*\"|'[^']*')*>")
SCRIPT = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.DOTALL | re.IGNORECASE)
SRC = re.compile(r"\bsrc\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", re.IGNORECASE)
# What a page must not hold: a handler in a tag, a tag that loads or sends, a style that loads.
FORBIDDEN = (
    (re.compile(r"\son[a-z]+\s*=", re.IGNORECASE), "a handler in a tag"),
    (re.compile(r"^<(?:iframe|object|embed|form|base)\b|http-equiv", re.IGNORECASE), "a tag"),
    (
        re.compile(
            r"^<(?!a\b)[^>]*\b(?:src|href|srcset)\s*=\s*[\"']?(?:[a-z]+:)?//", re.IGNORECASE
        ),
        "a file of another host",
    ),
)
STYLE_LOADS = re.compile(r"@import|url\(\s*[\"']?(?:[a-z]+:)?//", re.IGNORECASE)


def named(block: object) -> list[str]:
    """Return the pages and scripts that a block names."""
    pages = cast("dict[str, object]", block).get("pages", [])
    return [str(name) for name in cast("list[object]", pages)] if isinstance(pages, list) else []


def script_problems(text: str) -> list[str]:
    """Return what in a script would call the network."""
    calls = cast("list[str]", NETWORK.findall(text))
    return [f"calls the network: {call.strip()}" for call in sorted(set(calls))]


def html_problems(text: str, listed: list[str]) -> list[str]:
    """Return what in a page the course host would refuse, or what takes from elsewhere."""
    problems: list[str] = []
    for attributes, code in cast("list[tuple[str, str]]", SCRIPT.findall(text)):
        source = SRC.search(attributes)
        if source is None or code.strip():
            problems.append("an inline script: the LMS does not run it")
        elif "".join(source.groups(default="")) not in listed:
            problems.append(f"a script that `pages` does not name: {source.group(0)}")
    markup = SCRIPT.sub("", text)
    for tag in cast("list[str]", TAG.findall(markup)):
        problems += [f"{what}: {tag[:80]}" for pattern, what in FORBIDDEN if pattern.search(tag)]
    if STYLE_LOADS.search(markup):
        problems.append("a style that loads a file")
    return problems


def page_problems(root: Path, block: object, block_id: str) -> list[str]:
    """Return what is wrong in the `pages` of a block and in the files it names."""
    entry = cast("dict[str, object]", block)
    if not isinstance(entry.get("pages", []), list):
        return [f"{block_id}: pages is not a list of file names"]
    folder = root / "blocks" / block_id
    listed = named(block)
    problems: list[str] = []
    for name in listed:
        file = folder / name
        if not NAME.fullmatch(name):
            problems.append(f"{name}: not the name of a .html or .js file in the block folder")
        elif file.is_symlink() or not file.is_file():
            problems.append(f"{name}: no such file in the block folder")
        else:
            text = file.read_text(encoding="utf-8", errors="replace")
            found = script_problems(text) if name.endswith(".js") else html_problems(text, listed)
            problems += [f"{name}: {problem}" for problem in found]
    return [f"{block_id}: pages: {problem}" for problem in problems]


def unnamed(root: Path, block: object, block_id: str) -> list[str]:
    """Return the pages and scripts in a block folder that the site leaves out."""
    folder = root / "blocks" / block_id
    listed = named(block)
    fault = "is not in `pages`: the site leaves it out"
    return [
        f"{block_id}: {file.relative_to(folder).as_posix()} {fault}"
        for file in sorted(folder.rglob("*"))
        if file.suffix.lower() in SCRIPTED
        and file.relative_to(folder).as_posix() not in listed
        and "target" not in file.parts
    ]


def left_out(root: Path, blocks: list[object]) -> Callable[[str, list[str]], set[str]]:
    """Return the `ignore` of `shutil.copytree` over `blocks/`: every unnamed page and script.

    A symlink is left out too: it could lead outside the block folder.
    """
    kept = {
        root / "blocks" / str(cast("dict[str, object]", block)["id"]) / name
        for block in blocks
        for name in named(block)
        if NAME.fullmatch(name)
    }

    def ignore(folder: str, names: list[str]) -> set[str]:
        files = [Path(folder) / name for name in names]
        return {
            file.name
            for file in files
            if file.suffix.lower() in SCRIPTED and (file not in kept or file.is_symlink())
        }

    return ignore
