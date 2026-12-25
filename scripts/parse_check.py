#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Parse the Python files of the template with the oldest Python that the tool declares.

Usage: scripts/parse_check.py [FILE ...]   (default: template/tools/*.py and scripts/*.py)

The version comes from `requires-python` in pyproject.toml. Another interpreter would accept newer
syntax, so the check starts itself again under that version with `uv run`.
"""

import ast
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def declared() -> tuple[int, int]:
    """Return the oldest Python of `requires-python`."""
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    found = re.search(r'^requires-python = ">=(\d+)\.(\d+)"$', text, re.MULTILINE)
    if found is None:
        message = 'pyproject.toml: no `requires-python = ">=<major>.<minor>"`'
        raise SystemExit(message)
    return int(found[1]), int(found[2])


def main() -> int:
    """Parse every file; return 1 when one does not parse."""
    version = declared()
    if sys.version_info[:2] != version:
        wanted = f"{version[0]}.{version[1]}"
        command = ["uv", "run", "--no-project", "--python", wanted, "python", "-I", __file__]
        os.execvp("uv", [*command, *sys.argv[1:]])  # noqa: S606, S607 - fixed program, no shell
    files = [Path(name) for name in sys.argv[1:]] or [
        *sorted((ROOT / "template" / "tools").glob("*.py")),
        *sorted((ROOT / "scripts").glob("*.py")),
    ]
    failed = 0
    for file in files:
        try:
            _ = ast.parse(file.read_bytes(), str(file))
        except SyntaxError as error:
            failed += 1
            print(f"{file}:{error.lineno}: {error.msg}", file=sys.stderr)
    print(f"Python {version[0]}.{version[1]}: {len(files) - failed} of {len(files)} files parse")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
