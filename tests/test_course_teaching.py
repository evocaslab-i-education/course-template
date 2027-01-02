"""The five rules of a block that teaches, the list by score and the trials by people."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_check
import course_teaching
from test_course_links import block, manifest, write_course

RECALL = "## From memory\n\nWhich command lists files?\n\n"
TEXT = (
    "# Title\n\n"
    + RECALL
    + "## Run it\n\n**Guess first:** what does `ls` print?\n\n```bash\nls `a` `b` `c` `d` `e` `f`\n```\n\n"
    "## Change it\n\n**Your turn.** List another folder.\n\n"
    "## Alone\n\n**No recipe.** Find the largest file.\n"
)
CODE = 'def greet() -> str:\n    """Exercise 1."""\n    raise NotImplementedError\n'
MISTAKES = "format: mistakes/1\nexercises:\n  1:\n    prints it: |\n      print()\n"
TRIAL = "format: trial/1\ntrials:\n  - date: 2027-01-31\n    finished: true\n    minutes: 40\n"


def make(tmp_path: Path, text: str = TEXT, *, status: str = "draft", extra: str = "") -> Path:
    root = tmp_path / "demo"
    two = block("two", requires="one").replace("status: draft", f"status: {status}")
    write_course(root, manifest("demo", block("one") + two, head=extra))
    folder = root / "blocks" / "two"
    for lang in ("uk", "en"):
        _ = (folder / f"{lang}.md").write_text(text, encoding="utf-8")
    _ = (folder / "ex_greet_exercise.py").write_text(CODE, encoding="utf-8")
    _ = (folder / "mistakes.yaml").write_text(MISTAKES, encoding="utf-8")
    # The tests are written against the English marks.
    course = root / "course.yaml"
    _ = course.write_text(
        course.read_text(encoding="utf-8").replace("language: uk", "language: en"), encoding="utf-8"
    )
    return root


def missing(root: Path) -> list[str]:
    found = {one.block: one for one in course_teaching.scores(root)}
    return [name for name, _ in found["two"].missing]


def test_a_block_that_follows_the_rules_gets_no_warning(tmp_path: Path) -> None:
    root = make(tmp_path)
    assert missing(root) == []
    assert not [w for w in course_check.check(root)[1] if w.startswith("two: teaching")]


@pytest.mark.parametrize(
    ("old", "new", "rule"),
    [
        (RECALL, "", "recall"),
        ("Which command lists files?", "Think of files.", "recall"),
        ("**Guess first:** what does `ls` print?", "It prints names.", "early-task"),
        ("**No recipe.** Find", "Find", "open-task"),
        ("## Run it\n\n", "## Run it\n\n`g` `h` `i` `j` `k` `l`\n\n", "terms"),
    ],
)
def test_a_block_that_breaks_one_rule(tmp_path: Path, old: str, new: str, rule: str) -> None:
    root = make(tmp_path, TEXT.replace(old, new))
    assert missing(root) == [rule]
    warnings = [w for w in course_check.check(root)[1] if w.startswith("two: teaching 4/5")]
    assert len(warnings) == 1
    assert rule in warnings[0]


def test_an_exercise_without_a_recorded_wrong_answer(tmp_path: Path) -> None:
    root = make(tmp_path)
    (root / "blocks" / "two" / "mistakes.yaml").unlink()
    assert missing(root) == ["wrong-answers"]


def test_words_of_a_required_block_are_not_new(tmp_path: Path) -> None:
    root = make(tmp_path, TEXT.replace("## Run it\n\n", "## Run it\n\n`g` `h` `i` `j` `k` `l`\n\n"))
    _ = (root / "blocks" / "one" / "en.md").write_text("# One\n\n`g` `h` `i`\n", encoding="utf-8")
    assert missing(root) == []


def test_the_list_has_the_lowest_score_first(tmp_path: Path) -> None:
    root = make(tmp_path)
    _ = (root / "blocks" / "one" / "en.md").write_text("# One\n\nText.\n", encoding="utf-8")
    rows = course_teaching.table([root]).splitlines()[2:]
    assert [row.split("|")[2].strip() for row in rows] == ["one", "two"]


def ready_errors(root: Path) -> list[str]:
    return [e for e in course_check.check(root)[0] if "trial" in e]


def test_a_ready_block_needs_a_finished_trial(tmp_path: Path) -> None:
    root = make(tmp_path, status="ready")
    assert ready_errors(root) == ["two: ready, but no person has finished it in a trial (trials.yaml)"]
    file = root / "blocks" / "two" / "trials.yaml"
    _ = file.write_text(TRIAL.replace("finished: true", "finished: false"), encoding="utf-8")
    assert len(ready_errors(root)) == 1
    later = "    first_wrong: exercise-1\n    stopped_at: 2\n    later: {date: 2027-02-07, right: false}\n"
    _ = file.write_text(TRIAL + later, encoding="utf-8")
    assert ready_errors(root) == []


def test_a_block_named_as_waiting_only_warns(tmp_path: Path) -> None:
    root = make(tmp_path, status="ready", extra="teaching: {ready_without_trial: [two]}\n")
    assert ready_errors(root) == []
    assert [w for w in course_check.check(root)[1] if w.startswith("two: ready, but")]


@pytest.mark.parametrize(
    "content",
    [
        TRIAL + "    name: Ada\n",
        TRIAL + "    # Ada tried it\n",
        TRIAL.replace("trials:", "trials: &ada"),
        TRIAL + "    first_wrong: Ada\n",
        TRIAL.replace("minutes: 40", "minutes: Ada\n    minutes: 40"),
        TRIAL + "    later: {date: 2027-02-07, right: true, said: Ada}\n",
        TRIAL + "who: Ada\n",
    ],
)
def test_a_trial_has_no_room_for_a_person(tmp_path: Path, content: str) -> None:
    root = make(tmp_path)
    _ = (root / "blocks" / "two" / "trials.yaml").write_text(content, encoding="utf-8")
    assert [e for e in course_check.check(root)[0] if e.startswith("two/trials.yaml")]
