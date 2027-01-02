#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""The old name of the command `course`, kept for one release."""

import runpy
from pathlib import Path

_ = runpy.run_path(str(Path(__file__).resolve().parent.parent / "course"), run_name="__main__")
