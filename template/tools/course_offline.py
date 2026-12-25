"""The site without a network: the search over its blocks and the zip to read it from a disk."""

import html
import json
import re
import zipfile
from pathlib import Path
from typing import NamedTuple

ARCHIVE = "offline.zip"
# Written by the build for itself, not a part of the site.
MARKER = ".course-site"
TAG = re.compile(r"<[^>]*>")


class Found(NamedTuple):
    """One block page as the search knows it."""

    title: str
    # The address from the root of the site.
    url: str
    text: str


def found_page(title: str, url: str, body: str) -> Found:
    """Return the search entry of a page from its rendered text."""
    text = " ".join(html.unescape(TAG.sub(" ", body)).split())
    return Found(title, url, text)


def search_script(found: list[Found]) -> str:
    """Return the index as a script: a page opened from disk may not read a data file."""
    entries = [list(entry) for entry in found]
    return f"window.courseSearch = {json.dumps(entries, ensure_ascii=False)};\n"


def zip_site(out: Path, name: str) -> None:
    """Write the zip of the site into it; the same site gives the same bytes."""
    folder = re.sub(r"[^\w.-]", "-", name).strip(".-") or "course"
    files = sorted(
        path for path in out.rglob("*") if path.is_file() and path.name not in {ARCHIVE, MARKER}
    )
    with zipfile.ZipFile(out / ARCHIVE, "w") as archive:
        for path in files:
            # No time of the build in the zip.
            info = zipfile.ZipInfo(f"{folder}/{path.relative_to(out).as_posix()}")
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
