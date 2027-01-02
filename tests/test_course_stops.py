"""`course.py stops`: the report over share files, and the files it refuses."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course
import course_site
import course_stops
from test_course_links import block, manifest, write_course


def answer(q: str, first: str, **more: object) -> dict[str, object]:
    return {"block": "demo/one", "q": q, "rev": 1, "tries": 1, "first": first, "week": "2027-W01", **more}


def share(*answers: dict[str, object], finished: bool = False, name: str = "demo") -> str:
    blocks = [{"block": "demo/one", "version": 1, "finished": finished}]
    return json.dumps({"format": "course-share/1", "course": name, "blocks": blocks, "answers": list(answers)})


def folder_of(tmp_path: Path, *contents: str) -> tuple[Path, Path]:
    root = tmp_path / "demo"
    write_course(root, manifest("demo", block("one")))
    folder = tmp_path / "shares"
    folder.mkdir()
    for place, content in enumerate(contents):
        _ = (folder / f"olena-{place:02}.json").write_text(content, encoding="utf-8")
    return root, folder


def run(root: Path, folder: Path, capsys: pytest.CaptureFixture[str], *flags: str) -> tuple[int, str]:
    status = course.main(["--root", str(root), "stops", str(folder), *flags])
    return status, capsys.readouterr().out


def test_a_damaged_or_foreign_file_is_refused_and_the_rest_are_counted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good = share(answer("run", "right"))
    bad = [
        "not json",
        "[" * 100_000,
        '{"format":"course-progress/2","events":[]}',
        share(name="other"),
        good[:-1] + ',"name":"Olena"}',
        share(answer("run", "right", note="Olena")),
        share(answer("run", "right"), answer("run", "wrong")),
        share(answer("\u001b[2J", "right")),
        share(answer("run", "right", tries=True)),
        share({**answer("run", "right"), "block": "demo/two"}),
        " " * (course_stops.LIMIT + 1),
    ]
    root, folder = folder_of(tmp_path, good, *bad, good)
    (folder / "olena-folder").mkdir()
    _ = (folder / "olena-bytes").write_bytes(b"\xff\xfe")
    status, out = run(root, folder, capsys)
    assert status == 0
    assert f"2 files counted, {len(bad) + 2} refused" in out
    assert "right at the first try: 2 of 2" in out
    assert "olena" not in out.lower()


def test_a_small_group_has_counts_only(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    wrong = share(answer("run", "wrong", pick=["b"], later="right"), finished=True)
    right = share(answer("run", "right", later="right"))
    root, folder = folder_of(tmp_path, wrong, wrong, right, right)
    _, out = run(root, folder, capsys)
    assert "%" not in out
    assert "started: 4, finished: 2 of 4\n" in out
    assert "most common wrong answer: question run: b (learners: 2)" in out
    assert "right again after a week: 4 of 4\n" in out

    _ = (folder / "fifth.json").write_text(right, encoding="utf-8")
    _, out = run(root, folder, capsys)
    assert "finished: 2 of 5 (40 %)" in out
    assert "right at the first try: 3 of 5 (60 %)" in out


def test_a_measure_of_few_learners_has_no_percentage(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root, folder = folder_of(tmp_path, share(answer("run", "right", later="right")), *[share()] * 4)
    _, out = run(root, folder, capsys)
    assert "finished: 0 of 5 (0 %)" in out
    assert "right at the first try: 1 of 1\n" in out
    assert "right again after a week: 1 of 1\n" in out


def test_the_weakest_block_comes_first(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    blocks = [{"block": f"demo/{name}", "version": 1, "finished": name != "left"} for name in ("easy", "hard", "left")]
    answers = [
        {**answer("a", "right"), "block": "demo/easy"},
        {**answer("a", "wrong"), "block": "demo/hard"},
        {**answer("b", "right"), "block": "demo/hard"},
    ]
    content = json.dumps({"format": "course-share/1", "course": "demo", "blocks": blocks, "answers": answers})
    root, folder = folder_of(tmp_path, content)
    _, out = run(root, folder, capsys, "--json")
    found = json.loads(out)
    assert [row["block"] for row in found["blocks"]] == ["demo/left", "demo/hard", "demo/easy"]
    assert found["blocks"][1]["wrong"] == {"q": "a", "rev": 1, "pick": [], "learners": 1}


def test_no_counted_file_is_a_failure(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root, folder = folder_of(tmp_path, "{}")
    assert run(root, folder, capsys)[0] == 1


def test_the_report_reads_what_the_page_writes(tmp_path: Path) -> None:
    script = Path(__file__).parent.parent / "template" / "tools" / "course_share.js"
    code = (
        f"const s = require({json.dumps(str(script))});"
        "const events = [{id:'a',type:'answer',q:'demo/one#run',rev:1,at:'2027-01-04T10:00:00Z',"
        "day:'2027-01-04',result:'wrong',pick:['b']}];"
        "process.stdout.write(s.text(s.shareOf(events, 'demo', [{names:['demo/one'],version:1}],"
        "[{names:['demo/one'],questions:[['run',1]]}])));"
    )
    done = subprocess.run(["node", "-e", code], capture_output=True, check=True)
    found = course_stops.parse(done.stdout, "demo")
    assert found.answers == [course_stops.Answer("demo/one", "run", 1, "wrong", ("b",), "")]


def test_every_page_can_show_what_it_shares(tmp_path: Path) -> None:
    write_course(tmp_path / "demo", manifest("demo", block("one")))
    _ = course_site.build_site(tmp_path / "demo", tmp_path / "site")
    pages = [one.read_text("utf-8") for one in (tmp_path / "site").rglob("*.html")]
    logged = [one for one in pages if 'id="progress"' in one]
    assert logged and all('<div class="share"' in one for one in logged)
    assert any("sends nothing by itself" in one for one in logged)
    # course_progress.js writes to the first such line of the box: not one of the share part.
    boxes = [one.partition('<div class="share"')[2].partition("</details>")[0] for one in logged]
    assert all(box and 'role="status"' not in box for box in boxes)
    assert (tmp_path / "site" / "course_share.js").is_file()
