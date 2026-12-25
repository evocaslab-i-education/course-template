"""`just host` of a course: the pinned image serves a built site. Skipped without Docker."""

import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

TEMPLATE = Path(__file__).parent.parent / "template"
JUSTFILES = [TEMPLATE / f"{{% if toolchain == '{name}' %}}justfile{{% endif %}}" for name in ("python", "rust")]
IMAGE = re.compile(r"nginx:[\w.-]+@sha256:[0-9a-f]{64}")

sys.path.insert(0, str(TEMPLATE / "tools"))

import course_site
from test_course_links import block, manifest, write_course


def pinned() -> str:
    """Return the image of the recipe; both toolchains name the same one."""
    images = {found for file in JUSTFILES for found in IMAGE.findall(file.read_text("utf-8"))}
    assert len(images) == 1, images
    return images.pop()


def docker(*args: str) -> str:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=True, timeout=300).stdout.strip()


def test_both_courses_host_one_pinned_image() -> None:
    assert pinned()


@pytest.mark.skipif(
    not shutil.which("docker") or subprocess.run(["docker", "info"], capture_output=True, check=False).returncode != 0,
    reason="no Docker",
)
def test_the_container_serves_the_site(tmp_path: Path) -> None:
    write_course(tmp_path / "demo", manifest("demo", block("one")))
    _ = course_site.build_site(tmp_path / "demo", tmp_path / "site")
    # The server of the image is another user: it has to read the folder of a test.
    tmp_path.chmod(0o755)
    mount = f"{tmp_path / 'site'}:/usr/share/nginx/html:ro"
    container = docker("run", "--detach", "--rm", "-p", "127.0.0.1::80", "-v", mount, pinned())
    try:
        address = docker("port", container, "80/tcp").splitlines()[0]
        for _ in range(100):
            try:
                with urllib.request.urlopen(f"http://{address}/blocks/one/en.html", timeout=5) as answer:
                    page = answer.read().decode("utf-8")
                break
            except OSError:
                _ = subprocess.run(["docker", "top", container], capture_output=True, check=True)
        else:
            pytest.fail(docker("logs", container))
        assert "<h1>" in page
    finally:
        _ = docker("stop", container)
