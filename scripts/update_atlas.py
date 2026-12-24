#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Pin a release of evocaslab/atlas for the drawing of the tree: its version and the sha256 of each archive.

Usage: uv run --script scripts/update_atlas.py <version>      (such as 0.2.0)

The tests use a stand-in for Atlas. Run them once with the new program too: `COURSE_ATLAS=<program> just test`.
Before the commit, check where an archive was built: `gh attestation verify <archive> --repo evocaslab/atlas`.
"""

import json
import re
import sys
import urllib.request
from pathlib import Path

REPO = "evocaslab/atlas"
TOOLS = Path(__file__).resolve().parent.parent / "template" / "tools"


def main() -> None:
    """Read SHA256SUMS of the release and write the pin."""
    if len(sys.argv) != 2 or not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
        raise SystemExit(__doc__)
    version = sys.argv[1]
    text = (TOOLS / "course_atlas.py").read_text(encoding="utf-8")
    targets = re.findall(r'^    \("\w+", "\w+"\): "([a-z0-9_-]+)",$', text, re.MULTILINE)
    address = f"https://github.com/{REPO}/releases/download/v{version}/SHA256SUMS"
    with urllib.request.urlopen(address, timeout=30) as answer:
        lines = answer.read().decode("utf-8").splitlines()
    sums = {name.lstrip("*"): digest for digest, name in (line.split(maxsplit=1) for line in lines)}
    archives = {target: sums[f"evocaslab-atlas-{target}-v{version}.tar.gz"] for target in targets}
    pin = {"source": REPO, "version": version, "archives": archives}
    (TOOLS / "course_atlas.json").write_text(json.dumps(pin, indent=2) + "\n", encoding="utf-8")
    print(f"{REPO} {version}: {', '.join(targets)}")


if __name__ == "__main__":
    main()
