"""The pictures of a repo's architecture page: a model in `docs/architecture/pictures.yaml`, an SVG.

GitHub shows a committed SVG, not a model, so each picture of the file (format `pictures/1`, texts
in English) is drawn by Atlas to `docs/architecture/<id>.svg`, and `check` refuses an old one.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from course_atlas import SECONDS, atlas
from course_pictures import PICTURES_FILE, parse_pictures, write_model

if TYPE_CHECKING:
    from course_pictures import Picture

FOLDER = "docs/architecture"
MODEL = f"{FOLDER}/{PICTURES_FILE}"
DRAW = "course architecture"


def render(program: Path, picture: Picture) -> tuple[str, str]:
    """Return a picture as the text of its file, or an empty text and why Atlas refuses it."""
    with tempfile.TemporaryDirectory() as folder:
        write_model(picture, Path(folder), "en")
        options = ["--format", "svg", "--theme", "auto"]
        try:
            answer = subprocess.run(  # noqa: S603 - the pinned program, no shell
                [program, "render", "picture", folder, *options],
                capture_output=True,
                check=False,
                encoding="utf-8",
                timeout=SECONDS,
            )
        except subprocess.TimeoutExpired:
            return "", f"Atlas took more than {SECONDS} seconds"
    if answer.returncode:
        return "", f"Atlas refuses it: {' '.join(answer.stderr.split())}"
    # One newline at the end: the hooks of a repo would add or remove any other.
    return f"{answer.stdout.rstrip()}\n", ""


def architecture(root: Path, *, compare: bool) -> tuple[list[str], list[str]]:
    """Draw the pictures, or only compare them; return (errors, warnings)."""
    model = root / MODEL
    if not model.is_file():
        return [], []
    pictures, problems = parse_pictures(model.read_bytes(), ["en"])
    if problems:
        return [f"{MODEL}: {problem}" for problem in problems], []
    # A drawing needs the program; a comparison without the network only warns.
    program = atlas(strict=not compare)
    if program is None:
        said = f"{MODEL}: not drawn, there is no Atlas here"
        return ([], [said]) if compare else ([said], [])
    errors: list[str] = []
    for picture in pictures.values():
        name = f"{FOLDER}/{picture.id}.svg"
        svg, problem = render(program, picture)
        if problem:
            errors.append(f"{MODEL}: {picture.id}: {problem}")
            continue
        file = root / name
        if not compare:
            _ = file.write_text(svg, encoding="utf-8")
        elif not file.is_file() or file.read_text(encoding="utf-8") != svg:
            errors.append(f"{name}: old or missing: run `{DRAW}`")
    return errors, []
