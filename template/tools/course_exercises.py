"""The exercises of a block: one written form, what breaks it, and which exercises are solved.

The forms, the only ones the tool accepts:

- Write it. Rust: a doc comment `/// Exercise <n>.` on a function whose body is only `todo!()`.
  Python: a function whose docstring starts with `Exercise <n>.` and whose body is only
  `raise NotImplementedError`.
- Complete it: `Exercise <n> (complete).` and a body with given code and one gap or more, each a
  `todo!()` or a `raise NotImplementedError`. It is solved when no gap is left.
- Fix it: `Exercise <n> (fix).` and a body that runs and is wrong or does less than asked. The
  text cannot show whether it is solved: at least one test must fail (course_fixes.py).
- Tests: `exercise_<n>...` (Rust) or `test_exercise_<n>...` (Python), in a test file with
  `exercise` in its name. Every exercise has a test and every such test has an exercise.

So a solution without the marker is found by its test, and a second definition of an exercise
function in any file by its name (course_definitions.py). Not found: a solution that has neither a
marker nor a test nor the name of an exercise, a method in a subclass or on a Rust type of the same
name with other fields, a Rust `use ... as`, and given code of a `complete` exercise that says
too much: a comment with the answer, or a gap that the code never reaches. A pack must not promise
more than this. A pack also takes a `fix` exercise that someone has solved.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from pathlib import PurePosixPath
from typing import NamedTuple

from course_definitions import (
    Definition,
    Rebound,
    blanked,
    body_end,
    definitions,
    is_not_implemented,
    python_rebound,
    rust_definitions,
    rust_type,
)
from markdown_it import MarkdownIt

# Recorded wrong answers (course_mistakes.py).
MISTAKES_FILE = "mistakes.yaml"
CODE_SUFFIXES = {".py", ".rs", ".sh", ".ps1"}
SOLUTION_NAME = re.compile(
    r"(?<![a-z])(solutions?|solved|answers?|answer[-_]key)(?![a-z])", re.IGNORECASE
)
SOLUTION_TITLE = re.compile(
    r"(solutions?|answers?|розв.?яз(ок|ки)|відповід[ьі]|решени[ея]|ответы?)\b", re.IGNORECASE
)
# A comment or a docstring line that starts with the word, in the right form or not.
LOOSE_MARK = re.compile(r"^[ \t]*(?:/{2,3}!?|/\*+|\*|#+|\"\"\"|''')[ \t]*Exercise\b", re.MULTILINE)
RUST_MARK = re.compile(
    r"^[ \t]*/// Exercise (\d+)(?: \((complete|fix)\))?\..*(?:\n[ \t]*///.*)*", re.MULTILINE
)
RUST_FUNCTION = re.compile(r"[^{}]*?\bfn\s+(\w+)[^{}]*\{")
RUST_STUB = re.compile(r"\s*todo!\(\);?\s*\}")
RUST_GAP = re.compile(r"\btodo!\(\)")
PYTHON_MARK = re.compile(r"Exercise (\d+)(?: \((complete|fix)\))?\.")
# A stub at the start of a line or a body, not the word in a string.
STUB = re.compile(
    r"(?:^|\{)[ \t]*(?:(?:todo|unimplemented)!\(|raise NotImplementedError\b)", re.MULTILINE
)
# Tokens that hold no code.
LAYOUT = {tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT}
TEST_NAME = {
    ".rs": re.compile(r"\bfn exercise_(?P<n>\d+)(?!\d)"),
    ".py": re.compile(r"\bdef test_exercise_(?P<n>\d+)(?!\d)"),
}


class Exercise(NamedTuple):
    """One marked exercise."""

    file: str
    number: int
    name: str
    # The type or class of a method, else "": `add` and `fmt` belong to many types.
    owner: str
    solved: bool
    # The stubs of its body that `STUB` finds.
    stubs: int
    # A part of the body is given: the form `Exercise <n> (complete).`.
    complete: bool = False
    # A form with given code, but without any.
    bare: bool = False
    # Given code with a fault: the form `Exercise <n> (fix).`.
    fix: bool = False


def is_test(name: str) -> bool:
    """Say whether a file of a block is a test."""
    path = PurePosixPath(name)
    return "tests" in path.parts[:-1] or path.name.startswith("test_")


def exercise_tests(files: dict[str, bytes]) -> list[str]:
    """Return the tests that check the exercises: test files with `exercise` in their name."""
    return [
        name
        for name in files
        if is_test(name)
        and PurePosixPath(name).suffix in CODE_SUFFIXES
        and "exercise" in PurePosixPath(name).name
    ]


def rust_exercises(file: str, text: str) -> list[Exercise]:
    """Return the marked functions of a Rust file."""
    owners = {item.at: item.owner for item in rust_definitions(text)}
    plain = blanked(text)
    found: list[Exercise] = []
    for mark in RUST_MARK.finditer(text):
        function = RUST_FUNCTION.match(text, mark.end())
        if function:
            start, form = function.end(), mark[2] or ""
            complete, fix = form == "complete", form == "fix"
            end = body_end(plain, start)
            bare = RUST_STUB.match(text, start) is not None
            solved = not (fix or (RUST_GAP.search(plain, start, end) if complete else bare))
            owner = owners.get(function.start(1), "")
            stubs = len(STUB.findall(text[start - 1 : end]))
            found.append(
                Exercise(
                    file,
                    int(mark[1]),
                    function[1],
                    owner,
                    solved,
                    stubs,
                    complete,
                    (complete or fix) and bare,
                    fix,
                )
            )
    return found


def python_exercises(file: str, text: str) -> list[Exercise]:
    """Return the marked functions of a Python file."""
    found: list[Exercise] = []
    tree = ast.parse(text)
    tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    lines = text.split("\n")
    owners = {
        item: node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        for item in node.body
    }
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        mark = PYTHON_MARK.match(ast.get_docstring(node) or "")
        if mark:
            complete, fix = mark[2] == "complete", mark[2] == "fix"
            bare = is_python_stub(node, tokens)
            gaps = [
                item
                for item in ast.walk(node)
                if isinstance(item, ast.stmt) and is_not_implemented(item)
            ]
            solved = not (fix or (gaps if complete else bare))
            body = "\n".join(lines[node.lineno - 1 : node.end_lineno])
            found.append(
                Exercise(
                    file,
                    int(mark[1]),
                    node.name,
                    owners.get(node, ""),
                    solved,
                    len(STUB.findall(body)),
                    complete,
                    (complete or fix) and bare,
                    fix,
                )
            )
    return found


def is_python_stub(
    node: ast.FunctionDef | ast.AsyncFunctionDef, tokens: list[tokenize.TokenInfo]
) -> bool:
    """Say whether a body after its docstring is only `raise NotImplementedError`.

    A comment in the body counts as a solution: the learner would read it.
    """
    document, *rest = node.body
    if len(rest) != 1 or not is_not_implemented(rest[0]):
        return False
    start, end = document.end_lineno or 0, rest[0].end_lineno or 0
    for token in tokens:
        line, column = token.start
        if token.type == tokenize.COMMENT:
            if start <= line <= end or (line > end and column > node.col_offset):
                return False
        elif line > end and token.type not in LAYOUT:
            break
    return True


def exercises(files: dict[str, bytes]) -> tuple[list[Exercise], list[str]]:
    """Return the marked exercises of a block, and what breaks the form in the files with them."""
    found: list[Exercise] = []
    problems: list[str] = []
    readers = {".rs": rust_exercises, ".py": python_exercises}
    for name, content in files.items():
        suffix = PurePosixPath(name).suffix
        if suffix not in CODE_SUFFIXES:
            continue
        text = content.decode("utf-8", errors="replace")
        loose = len(LOOSE_MARK.findall(text))
        if not loose:
            continue
        if is_test(name):
            problems.append(f"{name}: a test file holds no exercise")
            continue
        try:
            here = readers[suffix](name, text) if suffix in readers else []
        except SyntaxError as error:
            problems.append(f"{name}: cannot be read ({error.msg})")
            continue
        if loose != len(here):
            form = (
                "in the form `Exercise <n>.`, `Exercise <n> (complete).` or"
                " `Exercise <n> (fix).` on a function (see tools/course_exercises.py)"
            )
            problems.append(f"{name}: {loose} exercise comments, but {len(here)} {form}")
        elif len(STUB.findall(text)) > sum(item.stubs for item in here if not item.solved):
            problems.append(f"{name}: a stub without the marker `Exercise <n>.`")
        for item in here:
            if item.bare:
                form = "fix" if item.fix else "complete"
                gives = f"{name}: exercise {item.number} gives no code"
                problems.append(f"{gives}: leave out `({form})`")
        found += here
    return found, problems


def marking_problems(files: dict[str, bytes]) -> list[str]:
    """Return what breaks the form of the exercises, solved or not."""
    found, problems = exercises(files)
    numbers = [item.number for item in found]
    problems += [
        f"exercise {n} is there twice" for n in sorted(set(numbers)) if numbers.count(n) > 1
    ]
    tested: set[int] = set()
    for name, content in files.items():
        pattern = TEST_NAME.get(PurePosixPath(name).suffix)
        text = content.decode("utf-8", errors="replace")
        here = (
            {int(m["n"]) for m in pattern.finditer(text)}
            if pattern and is_test(name)
            else set[int]()
        )
        if name in exercise_tests(files) and not here:
            problems.append(f"{name}: no test is named after an exercise (`exercise_<n>`)")
        tested |= here
    problems += [f"test of exercise {n}: no marked exercise" for n in sorted(tested - set(numbers))]
    problems += [f"exercise {n} has no test" for n in sorted(set(numbers) - tested)]
    return problems


def text_solutions(name: str, text: str, marked: list[Exercise]) -> list[str]:
    """Return the solutions in a text: code under a solution heading, or of an exercise function."""
    problems: list[str] = []
    solution = 0
    tokens = MarkdownIt("commonmark").parse(text)
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            level, title = int(token.tag[1:]), tokens[index + 1].content
            if SOLUTION_TITLE.match(title):
                # The self-check has answers: only its exercise functions are refused.
                solution = 0 if name.startswith("self-check.") else level
            elif level <= solution:
                solution = 0
        elif token.type in {"fence", "code_block"}:
            if name.startswith("hints."):
                problems.append(f"{name}: a hint holds no code block")
            elif solution:
                problems.append(f"{name}: code under a solution heading")
            problems += [
                f"{name}: code of the exercise {n}" for n in defined(token.content, marked)
            ]
    return problems


def is_of(item: Definition, exercise: Exercise) -> bool:
    """Say whether a definition solves an exercise: its name, and for a method also its type.

    An excerpt may show a method without its `impl`, so there the name is enough.
    """
    return item.name == exercise.name and (
        not exercise.owner or item.owner == exercise.owner or (item.excerpt and not item.owner)
    )


def defined(code: str, marked: list[Exercise]) -> list[str]:
    """Return the names of the exercises that an excerpt of code defines with a body."""
    found = definitions(code, excerpt=True)
    return sorted({e.name for e in marked if any(is_of(item, e) for item in found)})


def set_again(exercise: Exercise, rebound: list[Rebound], local: set[str] | None) -> bool:
    """Say whether Python code sets the name of an exercise to something else.

    `local` holds the modules of the block for another file, which may import the exercise and use
    its name for a result. It is None for the file of the exercise.
    """
    for item in rebound:
        if item.name != exercise.name:
            continue
        if item.function and (not exercise.owner or item.owner == exercise.owner):
            source = item.source
            if local is None or source is None:
                return True
            if not source.startswith(".") and source.rpartition(".")[2] not in local:
                return True
        elif local is None and item.owner == exercise.owner:
            return True
    return False


def defined_in_file(
    name: str, code: str, marked: list[Exercise], files: dict[str, bytes]
) -> list[str]:
    """Return the exercises that a code file defines: its own a second time, or those of others."""
    found, rebound = definitions(code, excerpt=False), python_rebound(code)
    local = {part for file in files if file.endswith(".py") for part in module_parts(file)}
    names: set[str] = set()
    for exercise in marked:
        own = exercise.file == name
        # An exercise that is solved or has given code is its own first definition;
        # `exercise ... is solved` names a solved one.
        first = sum(
            (item.solved or item.complete or item.fix) and item.name == exercise.name
            for item in marked
            if own and item.file == name
        )
        if set_again(exercise, rebound, None if own else local) or (
            sum(is_of(item, exercise) for item in found) > first
            and (own or not is_other_type(name, code, exercise.owner, files))
        ):
            names.add(exercise.name)
    return sorted(names)


def module_parts(file: str) -> tuple[str, ...]:
    """Return the names under which a Python file can be imported."""
    return PurePosixPath(file).with_suffix("").parts


def is_other_type(name: str, code: str, owner: str, files: dict[str, bytes]) -> bool:
    """Say whether a Rust file has its own type with the name of an exercise's type.

    A worked example may have a `Config` with other fields than the `Config` of the exercises.
    """
    here = rust_type(code, owner) if owner and name.endswith(".rs") else ""
    return bool(here) and here not in {
        rust_type(content.decode("utf-8", errors="replace"), owner)
        for file, content in files.items()
        if file != name and file.endswith(".rs")
    }


def solution_problems(files: dict[str, bytes]) -> list[str]:
    """Return the solutions that the tool can find among the files of a block."""
    problems = [
        f"{name} looks like a solution file" for name in files if SOLUTION_NAME.search(name)
    ]
    found, _ = exercises(files)
    problems += [f"{item.file}: exercise {item.number} is solved" for item in found if item.solved]
    for name, content in files.items():
        text = content.decode("utf-8", errors="replace")
        if name.endswith(".md"):
            problems += text_solutions(name, text, found)
        elif PurePosixPath(name).suffix in CODE_SUFFIXES:
            names = defined_in_file(name, text, found, files)
            problems += [f"{name}: defines the exercise function {n}" for n in names]
    return problems
