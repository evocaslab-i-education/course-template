"""Shared courses: reading them with git at their pins, the lock, and moving a pin."""

import http.client
import io
import json
import os
import subprocess
import sys
import tarfile
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, cast

from course_closed import shown_sources
from course_map import (
    COMMIT,
    LOCK_NAME,
    LOCK_VERSION,
    REPO,
    Course,
    Courses,
    Lock,
    Node,
    all_words,
    load,
    load_all,
    lock_digest,
    need_box,
    parse_course,
    source_key,
    source_problem,
    words,
)

if TYPE_CHECKING:
    from http.client import HTTPResponse

# Set by git inside a hook; they would point our git calls at the wrong repository.
GIT_LOCAL_ENV = {"GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_PREFIX", "GIT_OBJECT_DIRECTORY"}


def git_bytes(folder: Path, *arguments: str) -> bytes | None:
    """Run git in a folder; None when it fails. It never asks for a password."""
    env = {name: value for name, value in os.environ.items() if name not in GIT_LOCAL_ENV}
    result = subprocess.run(  # noqa: S603 - fixed program, no shell
        ["git", "-c", "core.fsmonitor=false", "-C", str(folder), *arguments],  # noqa: S607 - git from PATH
        check=False,
        capture_output=True,
        env={**env, "GIT_TERMINAL_PROMPT": "0"},
    )
    return result.stdout if result.returncode == 0 else None


def cached(key: str) -> Path | None:
    """Return a bare repository that holds `<repo>@<commit>` already; nothing is fetched."""
    repo, _, commit = key.partition("@")
    if not REPO.match(repo) or not COMMIT.match(commit):
        return None
    folder = cache_folder(repo)
    if folder.is_dir() and git_bytes(folder, "cat-file", "-e", f"{commit}^{{commit}}") is not None:
        return folder
    return None


def cache_folder(repo: str) -> Path:
    """Return the place of a repository in the cache."""
    cache = os.environ.get("COURSE_CACHE") or str(Path.home() / ".cache" / "course-tool")
    return Path(cache) / f"{repo}.git"


def denied(key: str, repository: Path) -> str | None:
    """Return why a course that the lock calls public is not, by its own words at the pin."""
    repo, _, commit = key.partition("@")
    text = git_bytes(repository, "show", f"{commit}:course.yaml")
    course = cast("object", parse_course(text.decode("utf-8"))) if text is not None else None
    said = cast("dict[str, object]", course).get("visibility") if isinstance(course, dict) else None
    if said == "public":
        return None
    return f"{repo}: the lock says public, its course.yaml at {commit[:12]} does not"


def fetch(key: str) -> Path | None:
    """Return a bare repository that holds `<repo>@<commit>`, cached or fetched.

    None means no access to the repository. One that answers but has no such commit is an error:
    a pin to it is wrong or forged.
    """
    repo, _, commit = key.partition("@")
    if not REPO.match(repo) or not COMMIT.match(commit):
        return None
    folder = cache_folder(repo)
    if cached(key):
        return folder
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    base = os.environ.get("COURSE_GIT_BASE") or "https://github.com"
    if git_bytes(folder, "init", "--quiet", "--bare") is None:
        return None
    address, refspec = f"{base}/{repo}.git", f"{commit}:refs/pins/{commit}"
    if git_bytes(folder, "fetch", "--quiet", "--depth=1", address, refspec) is not None:
        return folder
    if git_bytes(folder, "ls-remote", "--quiet", address) is None:
        return None
    message = f"cannot read {key}: the repository has no such commit"
    raise SystemExit(message)


def archive_files(repository: Path, node: Node) -> dict[str, bytes]:
    """Return the files of a shared block by their path in its folder; no hidden files or links."""
    archive = git_bytes(
        repository, "archive", "--format=tar", node[0].partition("@")[2], f"blocks/{node[1]}"
    )
    files: dict[str, bytes] = {}
    if archive is None:
        return files
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar:
            parts = PurePosixPath(member.name).parts[2:]
            content = tar.extractfile(member) if member.isreg() else None
            if content is not None and parts and not any(part.startswith(".") for part in parts):
                files["/".join(parts)] = content.read()
    return files


class NoAccessError(SystemExit):
    """The repository of a source cannot be read from here."""


def read_source(key: str, *, linked: bool = False) -> Course:
    """Read the course map of a source at its pin, reduced to what the lock keeps.

    `linked`: only named and linked to, as by a roadmap (no licence needed).
    """
    folder = fetch(key)
    commit = key.partition("@")[2]
    if folder is None:
        message = f"cannot read {key}: no access to the repository"
        raise NoAccessError(message)
    text = git_bytes(folder, "show", f"{commit}:course.yaml")
    if text is None:
        message = f"{key}: has no course.yaml"
        raise SystemExit(message)
    course = parse_course(text.decode("utf-8"))
    problem = source_problem(key, course, linked=linked)
    if problem:
        raise SystemExit(problem)
    kept = {
        "format",
        "course",
        "publisher",
        "version",
        "aliases",
        "language",
        "languages",
        "visibility",
        "licence",
        "authors",
        "uses",
        "skills",
        "moved",
        "blocks",
    }
    return cast(
        "Course", cast("object", {**{k: v for k, v in course.items() if k in kept}, "paths": []})
    )


def lock_text(course: Course, known: Courses | None = None, *, linked: bool = False) -> str:
    """Return course.lock.json for the pins of a course, or the lock of a roadmap (`linked`).

    A source without access is an error, or with `known` its entry there and a warning.
    """
    sources: dict[str, Course] = {}
    todo = [course]
    while todo:
        for alias, source in todo.pop().get("uses", {}).items():
            if not COMMIT.match(str(source.get("commit", ""))):
                message = f"uses {alias}: no pinned commit (all 40 characters)"
                raise SystemExit(message)
            key = source_key(source)
            if key not in sources:
                try:
                    sources[key] = read_source(key, linked=linked)
                except NoAccessError:
                    if key not in (known or {}):
                        raise
                    print(f"warning: not compared, no access: {key}", file=sys.stderr)
                    sources[key] = cast("Courses", known)[key]
                todo.append(sources[key])
    # A roadmap names blocks in its stages, which only it knows.
    sources = dict(sorted((sources if linked else shown_sources(course, sources)).items()))
    lock: Lock = {"lock": LOCK_VERSION, "digest": lock_digest(sources), "sources": sources}
    return json.dumps(lock, ensure_ascii=False, indent=2) + "\n"


def lock_is_current(root: Path, *, skip_unreadable: bool = False) -> bool:
    """Compare course.lock.json with the sources at their pins (or with those we can read)."""
    file = root / LOCK_NAME
    course = load(root)
    if not course.get("uses"):
        return not file.exists()
    if not file.is_file():
        return False
    known = load_all(root) if skip_unreadable else None
    return file.read_text(encoding="utf-8") == lock_text(course, known)


def refresh_boxes(root: Path) -> None:
    """Rewrite the "you need first" line of the blocks that require a shared block."""
    courses = load_all(root)
    course = courses[""]
    for block in course["blocks"]:
        if not any(":" in ref for ref in block["requires"]):
            continue
        for lang in course["languages"]:
            file = root / "blocks" / block["id"] / f"{lang}.md"
            if not all_words(lang) or not file.is_file():
                continue
            lines = file.read_text(encoding="utf-8").split("\n")
            if lines[2:3] and lines[2].startswith(f"> {words('block', lang)['need']}"):
                lines[2] = need_box(course, block, lang, courses)
                _ = file.write_text("\n".join(lines), encoding="utf-8")


def write_lock(root: Path) -> None:
    """Write course.lock.json from the pins, or remove it when the course uses no source."""
    course = load(root)
    if course.get("uses"):
        _ = (root / LOCK_NAME).write_text(lock_text(course), encoding="utf-8")
    else:
        (root / LOCK_NAME).unlink(missing_ok=True)
    refresh_boxes(root)


def pin(root: Path, alias: str, commit: str) -> None:
    """Move a source to a commit in course.yaml, the lock and the texts; all or nothing."""
    source = load(root).get("uses", {}).get(alias)
    if source is None or not COMMIT.match(str(source.get("commit", ""))):
        message = f"uses {alias}: first write its repo and commit in course.yaml, then run `lock`"
        raise SystemExit(message)
    if not COMMIT.match(commit):
        message = f"{commit}: a pin is a full 40-character commit"
        raise SystemExit(message)
    repo, old = source["repo"], source["commit"]
    _ = read_source(f"{repo}@{commit}")
    manifest = root / "course.yaml"
    text = manifest.read_text(encoding="utf-8").replace(old, commit)
    lock = lock_text(parse_course(text))
    _ = manifest.write_text(text, encoding="utf-8")
    _ = (root / LOCK_NAME).write_text(lock, encoding="utf-8")
    for file in sorted((root / "blocks").glob("*/*.md")):
        before = file.read_text(encoding="utf-8")
        after = before.replace(f"/{repo}/blob/{old}/", f"/{repo}/blob/{commit}/")
        if after != before:
            _ = file.write_text(after, encoding="utf-8")
    refresh_boxes(root)
    print(f"{alias}: {old[:12]} -> {commit[:12]}")
    print(f"review: https://github.com/{repo}/compare/{old}...{commit}")


def public_addresses(courses: Courses, repository: str | None) -> list[str]:
    """Return the address of every course here that calls itself public, sources included."""
    own = [f"https://github.com/{repository}"] if repository else []
    found = own if courses[""].get("visibility") == "public" else []
    for key, source in courses.items():
        repo, _, commit = key.partition("@")
        if key and source.get("visibility") == "public":
            found.append(f"https://github.com/{repo}/tree/{commit}")
    return found


def dead_courses(courses: Courses, repository: str | None) -> list[str]:
    """Return the courses that call themselves public and do not open for a visitor."""
    found = map(dead_address, public_addresses(courses, repository))
    return [f"a course declared public does not open: {problem}" for problem in found if problem]


def dead_links(course: Course) -> list[str]:
    """Return the public `see` links that do not open for a visitor who is not signed in."""
    links = [link for block in course["blocks"] for link in block.get("see", [])]
    urls = {link.get("url", "") for link in links if link.get("visibility") == "public"}
    return [problem for url in sorted(urls) if (problem := dead_address(url))]


def dead_address(url: str) -> str | None:
    """Return why an address does not open for a visitor who is not signed in, or None."""
    if not url.startswith("https://"):
        return f"{url or 'a public link without a url'}: not https"
    request = urllib.request.Request(url, headers={"User-Agent": "course-tool"})  # noqa: S310 - https only
    try:
        with cast(
            "HTTPResponse",
            urllib.request.urlopen(request, timeout=20),  # noqa: S310 - https only
        ) as answer:
            final = answer.url
    except (OSError, http.client.HTTPException) as error:  # a cut answer is not an OSError
        return f"{url}: {error}"
    # A sign-in page answers 200 on another host.
    if urllib.parse.urlsplit(final).hostname != urllib.parse.urlsplit(url).hostname:
        return f"{url}: leads to {final}"
    return None
