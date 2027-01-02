"""The way from a lesson to its authors: the "Report or suggest" link of a public course.

The link opens the issue form `.github/ISSUE_TEMPLATE/lesson.yml` with the lesson, its version
and its page filled in: GitHub fills a text field of a form from the query parameter named as the
field's `id`.
"""

from __future__ import annotations

import html
import re
from typing import TYPE_CHECKING, cast
from urllib.parse import quote, urlencode

import yaml
from course_map import Course, words

if TYPE_CHECKING:
    from pathlib import Path

FORM = "lesson.yml"
# `copier` writes it; its `owner` and `name` are the repository of the course.
ANSWERS = ".copier-answers.yml"
REPOSITORY = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+")
EMAIL = re.compile(r"[A-Za-z0-9._+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
# What a public course says about itself: a list of courses and a complete link to a page need it.
PUBLIC_KEYS = ("site", "title", "description", "licence")


def answered(root: Path) -> str | None:
    """Return `owner/name` as copier was told it; None without a readable answers file."""
    file = root / ANSWERS
    if not file.is_file():
        return None
    try:
        answers = cast("object", yaml.safe_load(file.read_text(encoding="utf-8")))
    except yaml.YAMLError:
        return None
    if not isinstance(answers, dict):
        return None
    found = cast("dict[str, object]", answers)
    if not {"owner", "name"} <= found.keys():
        return None
    return f"{found['owner']}/{found['name']}"


def repository(root: Path, course: Course) -> str | None:
    """Return `owner/name` of the course: `repository` of course.yaml, else the copier answers."""
    given = cast("object", course.get("repository", answered(root)))
    return given if isinstance(given, str) and REPOSITORY.fullmatch(given) else None


def public_problems(course: Course) -> list[str]:
    """Return what course.yaml lacks for a public course; a private one needs none of it."""
    problems: list[str] = []
    email = cast("object", course.get("feedback_email"))
    if email is not None and not (isinstance(email, str) and EMAIL.fullmatch(email)):
        problems.append(f"course.yaml: feedback_email is not an e-mail address: {email!r}")
    if course.get("visibility") != "public":
        return problems
    missing = [key for key in PUBLIC_KEYS if not course.get(key)]
    return problems + [f"course.yaml: a public course needs `{key}`" for key in missing]


def repository_problems(root: Path, course: Course) -> list[str]:
    """Return a problem when a public course has no repository to report to."""
    if course.get("visibility") != "public" or repository(root, course):
        return []
    needed = f"`repository: <owner>/<name>` (or `owner` and `name` in {ANSWERS})"
    return [f"course.yaml: a public course needs {needed}"]


def in_all(key: str, course: Course) -> str:
    """Return a text of the site in every language of the course; English comes first."""
    languages = sorted(course["languages"], key=lambda lang: lang != "en")
    return " · ".join(words("site", lang)[key] for lang in languages)


def report_line(root: Path, course: Course, lesson: str, version: int, address: str) -> str:
    """Return the line at the end of a lesson page; empty for a course that is not public.

    `address` is the page from the root of the site; without `site` the form gets it alone.
    """
    name = repository(root, course)
    if course.get("visibility") != "public" or name is None:
        return ""
    page = course.get("site", "") + address
    query = {"template": FORM, "lesson": lesson, "version": version, "page": page}
    form = f"https://github.com/{name}/issues/new?{urlencode(query, quote_via=quote)}"
    links = [(form, in_all("report", course))]
    if email := course.get("feedback_email"):
        subject = {"subject": f"{course['course']}: {lesson} (version {version})"}
        mail = f"mailto:{email}?{urlencode(subject, quote_via=quote)}"
        links.append((mail, in_all("by_mail", course)))
    shown = " · ".join(
        f'<a href="{html.escape(url)}">{html.escape(text)}</a>' for url, text in links
    )
    return f'<p class="report">{shown}</p>\n'
