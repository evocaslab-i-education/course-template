#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["markdown-it-py>=3.0.0", "pygments>=2.19.0", "pyyaml>=6.0.2"]
# ///
"""Draw docs/architecture/parts.svg, the picture of ARCHITECTURE.md, with the pinned Atlas.

Usage: scripts/architecture.py [--check]

GitHub shows a committed SVG, not a model. `--check` writes nothing and fails when the file is old.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "template" / "tools"))

from course_architecture import architecture  # noqa: E402 - the tool is not installed


def main() -> int:
    """Draw the picture, or compare it."""
    errors, warnings = architecture(ROOT, compare="--check" in sys.argv[1:])
    # The gate of the template does not pass without comparing.
    problems = errors + warnings
    if problems:
        text = "\n".join(problems).replace("course architecture", "just architecture")
        print(text, file=sys.stderr)
    return int(bool(problems))


if __name__ == "__main__":
    sys.exit(main())
