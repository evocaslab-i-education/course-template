#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["markdown-it-py>=3.0.0", "pygments>=2.19.0", "pyyaml>=6.0.2"]
# ///
"""Draw docs/architecture/parts.svg, the picture of ARCHITECTURE.md, with the pinned Atlas.

Usage: scripts/architecture.py [--check]

GitHub shows a committed SVG, not a model. `--check` writes nothing and fails when the file is old.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "template" / "tools"))

from course_atlas import SECONDS, atlas  # noqa: E402 - the tool is not installed
from course_pictures import parse_pictures, write_model  # noqa: E402

FOLDER = ROOT / "docs" / "architecture"


def main() -> int:
    """Draw the picture, or compare it."""
    pictures, problems = parse_pictures((FOLDER / "pictures.yaml").read_bytes(), ["en"])
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    program = atlas(strict=True)
    if program is None:
        print("architecture: no Atlas for this machine", file=sys.stderr)
        return 1
    file = FOLDER / "parts.svg"
    with tempfile.TemporaryDirectory() as folder:
        write_model(pictures["parts"], Path(folder), "en")
        command = [program, "render", "picture", folder, "--format", "svg", "--theme", "auto"]
        svg = subprocess.run(  # noqa: S603 - the pinned program, no shell
            command, capture_output=True, check=True, encoding="utf-8", timeout=SECONDS
        ).stdout
    if "--check" not in sys.argv[1:]:
        _ = file.write_text(svg, encoding="utf-8")
    elif not file.is_file() or file.read_text(encoding="utf-8") != svg:
        print("docs/architecture/parts.svg is old: run `just architecture`", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
