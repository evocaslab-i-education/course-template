#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Copy the static files of evocaslab/ui into the template at a release tag, checked with the kit's own manifest.

Usage: uv run --script scripts/update_ui.py <tag>      (such as v0.77.0)
"""

import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

REPO = "evocaslab/ui"
FILES = ("tokens.css", "ui.css", "parts.css", "code.css", "ui.js", "theme-init.js")
FOLDER = Path(__file__).resolve().parent.parent / "template" / "tools" / "course_ui"


def read(address: str) -> bytes:
    """Return a public file of GitHub."""
    with urllib.request.urlopen(address, timeout=30) as answer:
        return answer.read()


def main() -> None:
    """Fetch, compare with the manifest of the tag, then write."""
    if len(sys.argv) != 2 or not re.fullmatch(r"v\d+\.\d+\.\d+", sys.argv[1]):
        raise SystemExit(__doc__)
    tag = sys.argv[1]
    commit = json.loads(read(f"https://api.github.com/repos/{REPO}/commits/{tag}"))["sha"]
    base = f"https://raw.githubusercontent.com/{REPO}/{commit}"
    manifest = json.loads(read(f"{base}/src/static/manifest.json"))["files"]
    contents = {name: read(f"{base}/src/static/{name}") for name in FILES}
    hashes = {name: hashlib.sha256(content).hexdigest() for name, content in contents.items()}
    unlisted = [name for name in FILES if name not in manifest]
    wrong = [n for n in FILES if n in manifest and hashes[n] != manifest[n]["sha256"]]
    if wrong:
        raise SystemExit(f"{tag}: differs from the manifest: {', '.join(wrong)}")
    FOLDER.mkdir(exist_ok=True)
    for name, content in contents.items():
        (FOLDER / name).write_bytes(content)
    (FOLDER / "LICENSE").write_bytes(read(f"{base}/LICENSE"))
    kit = {"source": REPO, "tag": tag, "commit": commit, "files": hashes}
    (FOLDER / "kit.json").write_text(json.dumps(kit, indent=2) + "\n", encoding="utf-8")
    print(f"{REPO} {tag} ({commit[:12]}): {', '.join(FILES)}")
    if unlisted:
        print(f"not in the kit's manifest, taken by commit only: {', '.join(unlisted)}")


if __name__ == "__main__":
    main()
