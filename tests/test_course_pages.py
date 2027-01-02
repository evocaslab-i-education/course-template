"""The pages that a block names, and everything that the site refuses to carry."""

from pathlib import Path

from course_pages import left_out, page_problems, script_problems, unnamed

PAGE = """<!DOCTYPE html><html><body><a href="https://example.com/">ok</a><pre>&lt;script&gt;</pre>
<script src="a.js"></script></body></html>"""


def block(tmp_path: Path, files: dict[str, str]) -> Path:
    folder = tmp_path / "blocks" / "one"
    folder.mkdir(parents=True)
    for name, text in files.items():
        _ = (folder / name).write_text(text, encoding="utf-8")
    return folder


def problems(tmp_path: Path, pages: list[str]) -> str:
    return "\n".join(page_problems(tmp_path, {"id": "one", "pages": pages}, "one"))


def test_a_named_page_with_its_script_passes(tmp_path: Path) -> None:
    _ = block(tmp_path, {"a.html": PAGE, "a.js": "addEventListener('load', () => 1)"})
    assert problems(tmp_path, ["a.html", "a.js"]) == ""


def test_an_unnamed_file_is_left_out(tmp_path: Path) -> None:
    folder = block(tmp_path, {"a.html": PAGE, "a.js": "", "extra.js": "", "ex_one.py": ""})
    (folder / "link.html").symlink_to(folder / "a.html")
    entry = {"id": "one", "pages": ["a.html", "a.js", "link.html"]}
    names = ["a.html", "a.js", "extra.js", "ex_one.py", "link.html"]
    assert left_out(tmp_path, [entry])(str(folder), names) == {"extra.js", "link.html"}
    assert "extra.js is not in `pages`" in "".join(unnamed(tmp_path, entry, "one"))
    assert "does not name" in problems(tmp_path, ["a.html"])


def test_a_path_outside_the_block_folder_is_refused(tmp_path: Path) -> None:
    folder = block(tmp_path, {})
    _ = (tmp_path / "blocks" / "out.js").write_text("", encoding="utf-8")
    (folder / "link.js").symlink_to(tmp_path / "blocks" / "out.js")
    for name in ("../out.js", "/etc/passwd", "sub/a.js", ".a.js", "a.svg"):
        assert "not the name" in problems(tmp_path, [name]), name
    assert "no such file" in problems(tmp_path, ["link.js"])


def test_a_script_that_calls_the_network_fails(tmp_path: Path) -> None:
    for code in (
        "fetch('/x')",
        "new XMLHttpRequest()",
        "new WebSocket(u)",
        "navigator.sendBeacon(u)",
        "new Image().src = u",
        "import('./x.js')",
        "a.src = '//evil.example/x'",
        "location = 'https://evil.example/'",
    ):
        assert script_problems(code), code
    assert not script_problems("// git fetch, then look\nhistory.replaceState(null, '', '#2')")
    _ = block(tmp_path, {"a.js": "fetch('/x')"})
    assert "calls the network" in problems(tmp_path, ["a.js"])


def test_a_page_that_the_host_would_refuse_fails(tmp_path: Path) -> None:
    for number, markup in enumerate(
        (
            "<script>alert(1)</script>",
            '<button onclick="x()">x</button>',
            '<script src="https://evil.example/a.js"></script>',
            '<img src="//evil.example/p.png">',
            '<iframe src="a.html"></iframe>',
            "<style>@import 'x.css';</style>",
        )
    ):
        folder = tmp_path / str(number)
        _ = block(folder, {"a.html": markup})
        assert problems(folder, ["a.html"]), markup
