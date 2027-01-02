"""What a second reader of a lesson trips over: warnings of `check`."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_agent
import course_check
import course_map
import course_readers
from test_course_links import block, manifest, write_course

TASKS = '''"""Your turn."""


def total() -> int:
    """Exercise 1. Return the sum."""
    raise NotImplementedError


def names() -> int:
    """Exercise 2. Return the names."""
    raise NotImplementedError
'''
TESTS = """import pytest

TODO = pytest.mark.xfail(raises=NotImplementedError)


@TODO
def test_exercise_1_total() -> None: ...


@{second}
def test_exercise_2_names() -> None: ...
"""
TOLD = {"en": "## Exercises\n\n1. Add.\n2. List.\n", "uk": "## Вправи\n\n1. Додайте.\n2. Перелічіть.\n"}


def lesson(root: Path, second: str = "TODO", tasks: str = TASKS, **texts: str) -> list[str]:
    """Write a course of one block with two exercises and return the warnings of the readers."""
    write_course(root, manifest("demo", block("one")))
    folder = root / "blocks" / "one"
    _ = (folder / "ex_sum_exercise.py").write_text(tasks, encoding="utf-8")
    _ = (folder / "test_ex_sum_exercise.py").write_text(TESTS.format(second=second), encoding="utf-8")
    for lang, text in {**TOLD, **texts}.items():
        add(root, "one", lang, text)
    return course_readers.reader_warnings(root, course_map.load_all(root))


def add(root: Path, name: str, lang: str, text: str) -> None:
    file = root / "blocks" / name / f"{lang}.md"
    _ = file.write_text(f"{file.read_text(encoding='utf-8')}\n{text}", encoding="utf-8")


def linked(root: Path, text: str, head: str = "repository: acme/demo\n") -> list[str]:
    write_course(root, manifest("demo", block("one"), head=head))
    add(root, "one", "en", text)
    return course_readers.reader_warnings(root, course_map.load_all(root))


# The task of an exercise stands on the page.


def test_a_told_task_passes(tmp_path: Path) -> None:
    assert lesson(tmp_path) == []


@pytest.mark.parametrize(
    "text",
    [
        "## Вправи\n\n`total` додає числа, `names()` перелічує назви.\n",
        "## Вправа з кодом\n\n**Вправа 1.** Додайте.\n\n**Вправи 2.** Перелічіть.\n",
        "## Вправи\n\n1. Додайте:\n\n   ```bash\n   ls\n   ```\n\n2. Перелічіть.\n",
        "## 3. Вправи\n\n### Перша\n\n`total`\n\n### Друга\n\n`names`\n",
    ],
)
def test_a_task_is_told_by_its_name_or_its_number(tmp_path: Path, text: str) -> None:
    assert lesson(tmp_path, uk=text) == []


def test_a_task_only_in_the_docstring_is_reported_per_language(tmp_path: Path) -> None:
    text = "## Вправи\n\nРозв'яжіть дві вправи в `ex_sum_exercise.py`.\n\n## Далі\n\n1. total\n2. names\n"
    assert lesson(tmp_path, uk=text) == [
        "one/uk.md: the task of exercise 1, 2 is not on the page, only in the code"
    ]


def test_a_name_in_the_command_that_checks_it_tells_no_task(tmp_path: Path) -> None:
    text = "## Exercises\n\n1. Add.\n\n```bash\nuv run pytest --runxfail -k names\n```\n"
    assert lesson(tmp_path, en=text) == [
        "one/en.md: the task of exercise 2 is not on the page, only in the code"
    ]


def test_a_word_that_is_also_a_name_tells_no_task(tmp_path: Path) -> None:
    text = "## Exercises\n\nSolve both. The names are in the file, the total too.\n"
    assert "exercise 1, 2" in lesson(tmp_path, en=text)[0]


ONLY = TASKS.partition("\n\n\ndef names")[0].replace("the sum", "the sum on a `branch`")


@pytest.mark.parametrize(("text", "count"), [("Add on the `branch`.", 0), ("Open the file.", 1)])
def test_the_only_exercise_is_told_by_the_code_words_of_its_docstring(
    tmp_path: Path, text: str, count: int
) -> None:
    assert len(lesson(tmp_path, tasks=ONLY, en=f"## Practice\n\n{text}\n")) == count


# An exercise that is not solved never ends as a yellow pass.


@pytest.mark.parametrize(
    "mark",
    [
        "pytest.mark.xfail",
        "pytest.mark.xfail(raises=AssertionError)",
        "pytest.mark.xfail(raises=(NotImplementedError, KeyError))",
    ],
)
def test_a_mark_that_takes_a_wrong_answer_is_reported(tmp_path: Path, mark: str) -> None:
    [warning] = lesson(tmp_path, second=mark)
    assert warning.startswith("one/test_ex_sum_exercise.py: a wrong answer to exercise 2 ends as `xfailed`")


def test_a_mark_that_takes_it_under_a_name_is_reported(tmp_path: Path) -> None:
    [warning] = lesson(tmp_path, second='TODO\n@pytest.mark.xfail(reason="later")')
    assert "exercise 2" in warning


def test_an_exercise_to_fix_needs_such_a_mark(tmp_path: Path) -> None:
    tasks = TASKS.replace("Exercise 2.", "Exercise 2 (fix).").replace(
        'names."""\n    raise NotImplementedError', 'names."""\n    return 1'
    )
    assert lesson(tmp_path, "pytest.mark.xfail(raises=AssertionError)", tasks) == []


@pytest.mark.parametrize(
    "target", ["", " blocks", " blocks/one/test_ex_sum_exercise.py", " -q blocks/one/test_ex_sum_exercise.py"]
)
def test_a_command_that_shows_an_unsolved_one_yellow_is_reported(tmp_path: Path, target: str) -> None:
    text = f"{TOLD['en']}\n```bash\nuv run pytest{target}\n```\n"
    [warning] = lesson(tmp_path, en=text)
    assert warning.startswith(f"one/en.md: `uv run pytest{target}` shows an exercise")
    assert "--runxfail" in warning


@pytest.mark.parametrize(
    "line",
    [
        "uv run pytest --runxfail blocks/one",
        "uv run pytest blocks/one/test_ex_shown.py",
        "uv run pytest blocks/two",
        # The usual line of a lesson: all tests of its block.
        "uv run pytest blocks/one",
        "uv run pytest -q blocks/one/",
        "uv run --script tools/course.py check one",
        "uv add --dev pytest",
    ],
)
def test_another_command_passes(tmp_path: Path, line: str) -> None:
    assert lesson(tmp_path, en=f"{TOLD['en']}\n```bash\n{line}\n```\n") == []


# A link to a course that not everybody can open says so.


def test_a_link_to_a_repository_of_the_owner_needs_a_word(tmp_path: Path) -> None:
    text = "See [it](https://github.com/acme/other/blob/main/x.md).\n"
    assert linked(tmp_path, text) == [
        "one/en.md: the link to acme/other does not say whether everybody can open it: "
        'write "public" or "private" beside it'
    ]


@pytest.mark.parametrize(
    "text",
    [
        "See [it](https://github.com/acme/other) (a private course).\n",
        "See [it](https://github.com/acme/other), a public repository.\n",
        "Fork `https://github.com/<you>/other` or https://github.com/somebody/other.\n",
    ],
)
def test_a_link_with_a_word_or_of_another_owner_passes(tmp_path: Path, text: str) -> None:
    assert linked(tmp_path, text) == []


def test_the_word_of_another_paragraph_does_not_count(tmp_path: Path) -> None:
    text = "A private thing.\n\nSee https://github.com/acme/other.\n"
    assert len(linked(tmp_path, text)) == 1


@pytest.mark.parametrize("visibility", ["public", "private"])
def test_a_link_of_a_course_to_itself_passes(tmp_path: Path, visibility: str) -> None:
    head = f"repository: acme/demo\nvisibility: {visibility}\n"
    assert linked(tmp_path, "`git clone https://github.com/acme/demo.git`\n", head) == []


# A block uses only the skills that it or its `requires` teach.

SKILLS = (
    "skills:\n  one: {uk: 'Рядки', en: 'Rows'}\n  two: {uk: 'Запити JOIN', en: 'Queries with JOIN'}\n"
    "  three: {uk: 'Групи', en: 'Groups'}\n"
)
FENCE = "```sql\nSELECT a FROM b JOIN c\n```\n"


def skilled(root: Path, code: str, requires: str = "", head: str = SKILLS) -> list[str]:
    """Return the warnings of a course whose block `three` shows some code."""
    blocks = block("one") + block("two", "one") + block("three", requires)
    write_course(root, manifest("demo", blocks, head=head))
    add(root, "three", "en", code)
    return course_readers.reader_warnings(root, course_map.load_all(root))


def test_code_of_a_skill_that_nothing_taught_is_reported(tmp_path: Path) -> None:
    assert skilled(tmp_path, FENCE) == [
        "three: its code uses `JOIN`, the skill two of the block two, which it does not require"
    ]


def test_a_required_block_teaches_at_any_depth(tmp_path: Path) -> None:
    assert skilled(tmp_path, FENCE, "two") == []


def test_the_text_may_name_what_comes_later(tmp_path: Path) -> None:
    assert skilled(tmp_path, "Later you meet `JOIN`.\n\n```sql\nSELECT JOINED\n```\n") == []


def test_a_course_can_give_the_words_of_a_skill(tmp_path: Path) -> None:
    head = f"{SKILLS}skill_signs: {{two: ['git clone'], one: [grep]}}\n"
    found = skilled(tmp_path, "```bash\n$ git clone x\n```\n", head=head)
    assert found == [
        "three: its code uses `git clone`, the skill two of the block two, which it does not require"
    ]


def test_the_words_of_an_unknown_skill_are_reported(tmp_path: Path) -> None:
    assert skilled(tmp_path, "", head=f"{SKILLS}skill_signs: {{four: [x], two: x}}\n") == [
        "course.yaml: skill_signs: no block provides four",
        "course.yaml: skill_signs: two is not a list of words",
    ]


def test_a_course_without_skills_is_not_asked(tmp_path: Path) -> None:
    assert skilled(tmp_path, FENCE, head="") == []


def test_check_shows_them_as_warnings(tmp_path: Path) -> None:
    _ = skilled(tmp_path, FENCE)
    errors, warnings = course_check.check(tmp_path)
    assert not any("its code uses" in error for error in errors)
    assert any("its code uses" in warning for warning in warnings)
    [found] = [one for one in course_agent.findings(tmp_path) if "its code uses" in one["message"]]
    assert (found["level"], found["code"], found["file"]) == ("warning", "block", "blocks/three")
