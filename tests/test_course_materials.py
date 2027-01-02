"""Extra materials and the three times of a block: the check, the page, the tool and its URL safety."""

import contextlib
import json
import socket
import sys
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import override

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course
import course_check
import course_fetch
import course_map
import course_materials
import course_measure
import course_site
import course_time
from test_course_links import block, manifest, write_course

WHY = 'why: {uk: "Бо так.", en: "Because <it> helps."}'


def material(url: str, *, kind: str = "read", need: str = "needed", more: str = "") -> str:
    return (
        f"{{url: '{url}', title: 'A <page>', kind: {kind}, need: {need}, lang: en, {WHY},"
        f" checked: 2026-12-26{more}}}"
    )


ONE_PATH = "\n  - {id: all, title: {uk: Усе, en: All}, blocks: [one]}"


def course_of(root: Path, *materials: str, time: str = "") -> Path:
    listed = f", materials: [{', '.join(materials)}]" if materials else ""
    write_course(root, manifest("demo", block("one", more=listed + time), ONE_PATH))
    return root


def errors_of(root: Path) -> str:
    return "\n".join(course_check.check(root)[0])


# The check.


def test_check_takes_good_materials_and_a_time(tmp_path: Path) -> None:
    root = course_of(
        tmp_path,
        material("https://example.org/a", more=", minutes: 7"),
        material("https://example.org/b", kind="lookup", need="optional"),
        time=", time: {practise: 25, optional: 10}",
    )
    assert "material" not in errors_of(root)
    assert "time" not in errors_of(root)


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        (material("ftp://example.org/a", more=", minutes: 1"), "only http and https"),
        (material("http://127.0.0.1/a", more=", minutes: 1"), "private or loopback"),
        (material("http://localhost/a", more=", minutes: 1"), "this machine"),
        (material("https://me:pw@example.org/a", more=", minutes: 1"), "password"),
        (material("https://example.org/a", kind="listen"), "unknown kind 'listen'"),
        (material("https://example.org/a", need="maybe", more=", minutes: 1"), "need is not"),
        (material("https://example.org/a", kind="lookup", more=", minutes: 1"), "takes no minutes"),
        (material("https://example.org/a", more=", minutes: 0"), "minutes is not a whole number"),
        (material("https://example.org/a", more=", minutes: true"), "minutes is not a whole number"),
        (material("https://example.org/a", kind="do"), "no time; write minutes"),
        (material("https://example.org/a"), "no time; run `just materials`"),
        (material("https://example.org/a", more=", words: 5, minutes: 1"), "unknown key words"),
        ("{url: 'https://example.org/a', title: x, kind: read}", "no why.uk"),
        ("{url: 'https://example.org/a', title: x, kind: read}", "checked is not the day"),
        ("just-text", "not a mapping"),
    ],
)
def test_check_refuses_a_bad_material(tmp_path: Path, entry: str, expected: str) -> None:
    assert expected in errors_of(course_of(tmp_path, entry))


@pytest.mark.parametrize(
    ("time", "expected"),
    [
        (", time: 25", "time is not a mapping"),
        (", time: {read: 5}", "unknown key read"),
        (", time: {practise: 0}", "time.practise is not a whole number above 0"),
        (", materials: {url: x}", "material 1: url: only http and https"),
    ],
)
def test_check_refuses_a_bad_time(tmp_path: Path, time: str, expected: str) -> None:
    write_course(tmp_path, manifest("demo", block("one", more=time)))
    assert expected in errors_of(tmp_path)


def test_check_refuses_more_than_five_and_a_link_twice(tmp_path: Path) -> None:
    entries = [material(f"https://example.org/{n}", more=", minutes: 1") for n in range(5)]
    found = errors_of(course_of(tmp_path, *entries, entries[0]))
    assert "6 materials, at most 5" in found
    assert "the same url twice" in found


def test_a_date_stays_text_as_in_the_lock(tmp_path: Path) -> None:
    root = course_of(tmp_path, material("https://example.org/a", more=", minutes: 1"))
    loaded = course_map.load(root)
    assert '"checked": "2026-12-26"' in json.dumps(loaded["blocks"][0]["materials"][0])


def test_counted_numbers_give_the_time(tmp_path: Path) -> None:
    root = course_of(tmp_path, material("https://example.org/a"))
    numbers = {"https://example.org/a": course_materials.Numbers(1430, 0, 0)}
    _ = (root / "materials.lock.json").write_text(course_materials.numbers_text(numbers), "utf-8")
    assert "no time" not in errors_of(root)
    _ = (root / "materials.lock.json").write_text('{"lock": 1, "materials": {"x": {"words": "no"}}}', "utf-8")
    assert "materials.lock.json: not the file" in errors_of(root)


# The times and the page.


def test_count_of_a_text_and_its_time() -> None:
    text = "# Title\n\nOne two [three](https://x.invalid/a-b) <!-- not --> м'яч.\n\n```rust\nfn a() {}\n\nx\n```\n"
    assert course_time.count_markdown(text) == course_time.Counted(5, 2)
    english = course_time.reading_minutes(course_time.Counted(1428, 0), "en")
    assert round(english) == 10
    assert course_time.reading_minutes(course_time.Counted(1428, 0), "uk") > english


@pytest.mark.parametrize(
    ("minutes", "expected"), [(0.4, (0, 5)), (5, (5, 10)), (10, (5, 15)), (25, (20, 30)), (90, (70, 110))]
)
def test_a_time_is_a_rounded_range(minutes: float, expected: tuple[int, int]) -> None:
    assert course_time.span(minutes) == expected


def test_the_page_shows_three_times_and_optional_apart(tmp_path: Path) -> None:
    root = course_of(
        tmp_path / "demo",
        material("https://example.org/a?x=1&y=2", more=", minutes: 20"),
        material("https://example.org/b", kind="do", more=", minutes: 10"),
        material("https://example.org/c", kind="watch", need="optional", more=", minutes: 25"),
        material("https://example.org/d", kind="lookup", need="optional"),
        time=", minutes: 45, time: {practise: 15}",
    )
    _ = course_site.build_site(root, tmp_path / "site")
    page = (tmp_path / "site" / "blocks" / "one" / "en.html").read_text("utf-8")
    assert "<span>Reading: 15 to 25 min</span>" in page
    assert "<span>Practice (our estimate): 20 to 30 min</span>" in page
    assert "<span>Optional: 20 to 30 min</span>" in page
    assert "45 min" not in page
    needed, optional = page[page.index(">Extra materials<") :].split(">Optional</h3>")
    assert 'href="https://example.org/a?x=1&amp;y=2"' in needed
    assert "A &lt;page&gt;</a> (read, 15 to 25 min): Because &lt;it&gt; helps." in needed
    assert "(look up): " in optional
    assert "Читання" in (tmp_path / "site" / "blocks" / "one" / "uk.html").read_text("utf-8")
    # The first page still adds up `minutes`.
    assert "45 min" in (tmp_path / "site" / "index.en.html").read_text("utf-8")


def test_a_block_without_them_keeps_its_one_time(tmp_path: Path) -> None:
    write_course(tmp_path / "demo", manifest("demo", block("one", more=", minutes: 45")))
    _ = course_site.build_site(tmp_path / "demo", tmp_path / "site")
    page = (tmp_path / "site" / "blocks" / "one" / "en.html").read_text("utf-8")
    assert "<span>45 min</span>" in page
    assert "Reading:" not in page
    assert "Extra materials" not in page


def test_the_site_leaves_out_a_material_that_is_wrong(tmp_path: Path) -> None:
    root = course_of(tmp_path / "demo", material("javascript:alert(1)", more=", minutes: 1"))
    _ = course_site.build_site(root, tmp_path / "site")
    assert "javascript:" not in (tmp_path / "site" / "blocks" / "one" / "en.html").read_text("utf-8")


# The safety of the addresses.


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "::",
        "fe80::1%eth0",
        "fc00::1",
        "::ffff:127.0.0.1",
        "2002:7f00:1::",
        "64:ff9b::a00:1",
    ],
)
def test_an_address_that_is_not_public(address: str) -> None:
    assert not course_fetch.is_public(address)


@pytest.mark.parametrize("address", ["1.1.1.1", "93.184.216.34", "2606:4700:4700::1111"])
def test_a_public_address(address: str) -> None:
    assert course_fetch.is_public(address)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "gopher://example.org/",
        "http://127.1/",
        "http://[::1]/",
        "http://2130706433/",
        "http://0x7f.0.0.1/",
        "http://10.0.0.1/",
        "http://service.internal/",
        "https://exa mple.org/",
        "https://example.org/\r\nHost: x",
        "http://",
    ],
)
def test_a_fetch_is_refused_before_any_connection(url: str) -> None:
    with pytest.raises(course_fetch.FetchError):
        _ = course_fetch.fetch_page(url)


def test_a_name_with_one_private_address_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(course_fetch, "addresses", lambda _host, _port: ["1.1.1.1", "10.0.0.1"])
    with pytest.raises(course_fetch.FetchError, match="private or loopback"):
        _ = course_fetch.fetch_page("https://mixed.example.org/")


PAGE = (
    "<html><head><meta itemprop='duration' content='PT12M30S'></head><body><nav>menu words here</nav>"
    "<main><p>secret words of others</p><pre>a = 1\n\nb = 2\n</pre></main></body></html>"
)


class Server(BaseHTTPRequestHandler):
    """A site of a stranger on this machine."""

    # path -> (status, headers, body)
    answers: dict[str, tuple[int, dict[str, str], bytes]] = {}  # noqa: RUF012
    # path -> raw bytes written instead of an HTTP answer
    raw: dict[str, bytes] = {}  # noqa: RUF012
    # path -> seconds to pause between sending headers and body
    delays: dict[str, float] = {}  # noqa: RUF012

    def do_GET(self) -> None:  # noqa: N802
        if self.path in self.raw:
            _ = self.wfile.write(self.raw[self.path])
            return
        status, headers, body = self.answers.get(self.path, (404, {}, b""))
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        if delay := self.delays.get(self.path):
            self.wfile.flush()
            time.sleep(delay)
        with contextlib.suppress(OSError):
            _ = self.wfile.write(body)

    @override
    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Serve pages at 127.0.0.1, which alone counts as public here."""
    Server.answers = {"/a": (200, {"Content-Type": "text/html"}, PAGE.encode())}
    Server.raw = {}
    Server.delays = {}
    real = course_fetch.is_public
    monkeypatch.setattr(course_fetch, "is_public", lambda a: a == "127.0.0.1" or real(a))
    server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def redirect(to: str) -> tuple[int, dict[str, str], bytes]:
    return 302, {"Location": to}, b""


def test_a_redirect_is_followed_and_checked_again(site: str) -> None:
    Server.answers["/go"] = redirect("/a")
    assert course_fetch.fetch_page(f"{site}/go").url == f"{site}/a"
    for target in ("http://10.0.0.1/", "http://127.0.0.2/", "file:///etc/passwd", "http://[::1]/"):
        Server.answers["/go"] = redirect(target)
        with pytest.raises(course_fetch.FetchError, match="refused"):
            _ = course_fetch.fetch_page(f"{site}/go")
    Server.answers["/go"] = redirect("/go")
    with pytest.raises(course_fetch.FetchError, match="too many redirects"):
        _ = course_fetch.fetch_page(f"{site}/go")


def test_the_size_is_limited(site: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(course_fetch, "MOST_BYTES", 10)
    page = course_fetch.fetch_page(f"{site}/a")
    assert (len(page.body), page.cut) == (10, True)
    assert course_measure.page_numbers(page) is None


def test_a_compressed_response_is_refused(site: str) -> None:
    Server.answers["/gz"] = (200, {"Content-Encoding": "gzip"}, b"compressed-bytes")
    with pytest.raises(course_fetch.FetchError, match="compressed"):
        _ = course_fetch.fetch_page(f"{site}/gz")


def test_a_slow_response_is_stopped(site: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(course_fetch, "MOST_SECONDS", 0.01)
    Server.answers["/slow"] = (200, {"Content-Type": "text/plain"}, b"late")
    Server.delays["/slow"] = 0.05
    with pytest.raises(course_fetch.FetchError, match="too slow"):
        _ = course_fetch.fetch_page(f"{site}/slow")


def test_malformed_http_is_reported_without_server_text(site: str) -> None:
    sentinel = "secret-server-banner"
    Server.raw["/bad"] = f"NOT-HTTP {sentinel}\r\n\r\n".encode()
    with pytest.raises(course_fetch.FetchError, match="not an HTTP answer") as caught:
        _ = course_fetch.fetch_page(f"{site}/bad")
    assert sentinel not in str(caught.value)


def test_a_failed_connection_is_a_fetch_error_that_names_its_kind(
    site: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # TLS to the plain-HTTP site.
    monkeypatch.setattr(course_fetch, "addresses", lambda _host, _port: ["127.0.0.1"])
    secure = site.replace("http://127.0.0.1", "https://stranger.example.org")
    with pytest.raises(course_fetch.FetchError, match=r"^SSLError: "):
        _ = course_fetch.fetch_page(f"{secure}/a")
    # Bound and not listening: nobody answers there, and nobody else can take the port.
    with socket.socket() as closed:
        closed.bind(("127.0.0.1", 0))
        with pytest.raises(course_fetch.FetchError, match=r"^ConnectionRefusedError: "):
            _ = course_fetch.fetch_page(f"http://127.0.0.1:{closed.getsockname()[1]}/")


def test_the_tool_stores_numbers_only_and_reports_dead_and_changed(
    tmp_path: Path, site: str, capsys: pytest.CaptureFixture[str]
) -> None:
    # The check of a course refuses a loopback address: the file is read by the tool alone here.
    url = f"{site}/a".replace("127.0.0.1", "stranger.example.org")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(course_fetch, "addresses", lambda _host, _port: ["127.0.0.1"])
        root = course_of(
            tmp_path,
            material(url),
            material(url.replace("/a", "/gone"), kind="watch"),
        )
        assert course.main(["--root", str(root), "materials"]) == 1
        stored = (root / "materials.lock.json").read_text("utf-8")
        assert json.loads(stored)["materials"] == {url: {"words": 4, "code": 2, "seconds": 750}}
        assert "secret" not in stored
        said = capsys.readouterr()
        assert "dead: " in said.err
        assert "HTTP 404" in said.err
        assert "secret" not in said.err + said.out

        longer = PAGE.replace("secret words", "secret words " * 20)
        Server.answers["/a"] = (200, {"Content-Type": "text/html"}, longer.encode())
        Server.answers["/gone"] = Server.answers["/a"]
        found = course_measure.measure(root)
        assert [p for p in found.problems if p.startswith(f"changed: {url}: words 4 ->")]
        assert json.loads((root / "materials.lock.json").read_text("utf-8"))["materials"][url]["words"] == 4
        assert not course_measure.measure(root, update=True).problems
        assert json.loads((root / "materials.lock.json").read_text("utf-8"))["materials"][url]["words"] > 4


def test_a_link_that_moved_to_another_host_is_reported(tmp_path: Path, site: str) -> None:
    Server.answers["/out"] = redirect(f"{site}/a")
    url = f"{site}/out".replace("127.0.0.1", "stranger.example.org")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(course_fetch, "addresses", lambda _host, _port: ["127.0.0.1"])
        found = course_measure.measure(course_of(tmp_path, material(url)))
    assert found.problems[0].startswith(f"moved: {url}: leads to")


@pytest.mark.parametrize(
    ("text", "seconds"), [("723", 723), ("PT1H2M3S", 3723), ("P1DT0S", 86400), ("soon", 0), ("9" * 40, 0)]
)
def test_the_length_of_a_video(text: str, seconds: int) -> None:
    assert course_measure.seconds_of(text) == seconds


def test_the_length_of_a_video_in_the_data_of_a_page() -> None:
    body = b'<script type="application/ld+json">{"duration": "PT2M"}</script><p>x</p>'
    page = course_fetch.Page("https://example.org/", "text/html", "nonsense", body, False)
    assert course_measure.page_numbers(page) == course_materials.Numbers(1, 0, 120)
