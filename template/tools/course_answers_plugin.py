"""A pytest plugin: run the tests of the exercises with each shown code as the answer.

course_answers.py copies this file beside nothing else and starts pytest with it, inside the
environment of the course: no import of another file of the tool here.
"""

from __future__ import annotations

import ast
import inspect
import json
import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable

FOLDER = Path(os.environ["COURSE_ANSWERS"])
ASKED = json.loads((FOLDER / "asked.json").read_text(encoding="utf-8"))
CODES: list[str] = ASKED["codes"]
# The number of an exercise -> its module and function.
EXERCISES: dict[str, list[str]] = ASKED["exercises"]
NUMBER = re.compile(r"test_exercise_(\d+)(?!\d)")
RESULTS: list[tuple[str, int, bool]] = []
SHOWN = pytest.StashKey[tuple[str, int]]()


def parameters(function: Callable[..., Any]) -> int:
    """Return how many arguments a call may name by position."""
    return sum(
        one.kind in {one.POSITIONAL_ONLY, one.POSITIONAL_OR_KEYWORD}
        for one in inspect.signature(function).parameters.values()
    )


def answer(stub: Callable[..., Any], code: str) -> Callable[..., Any] | None:
    """Return the shown code as an answer: a text for a function that returns one, or a function."""
    count = parameters(stub)
    if count == 0 and inspect.signature(stub).return_annotation in {str, "str"}:
        return lambda: code
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return None
    kept = (ast.FunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)
    tree.body = [node for node in tree.body if isinstance(node, kept)]
    names = [node.name for node in tree.body if isinstance(node, ast.FunctionDef)]
    if not names:
        return None
    space = dict(vars(sys.modules[stub.__module__]))
    try:
        exec(compile(tree, "<shown>", "exec"), space)  # noqa: S102 - the lesson's own code
        # The last function of the code is the one that uses the others.
        found = next((space[name] for name in reversed(names)), None)
        return found if callable(found) and parameters(found) == count else None
    except Exception:  # noqa: BLE001 - a part of a lesson that does not stand alone
        return None


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    """Repeat a test of an exercise: once as it is (-1), then once for each code."""
    number = NUMBER.match(metafunc.function.__name__)
    if number and number[1] in EXERCISES:
        metafunc.parametrize("shown_answer", range(-1, len(CODES)), indirect=True)


@pytest.fixture(autouse=True)
def shown_answer(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Put the answer in the place of the exercise, also where the test imported it by name."""
    at = getattr(request, "param", None)
    if at is None:
        pytest.skip("not a test of an exercise")
    number = NUMBER.match(request.function.__name__)
    module, name = EXERCISES[number[1] if number else ""]
    if at >= 0:
        stub = getattr(sys.modules[module], name)
        new = answer(stub, CODES[at])
        if new is None:
            pytest.skip("not an answer")
        for holder in (sys.modules[module], request.module):
            for key in [key for key, value in vars(holder).items() if value is stub]:
                monkeypatch.setattr(holder, key, new)
    request.node.stash[SHOWN] = (number[1] if number else "", at)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item) -> Any:  # noqa: ANN401 - what pytest gives
    """Note whether each answer passed."""
    report = yield
    if report.when == "call" and SHOWN in item.stash:
        RESULTS.append((*item.stash[SHOWN], report.passed))
    return report


def pytest_sessionfinish() -> None:
    """Write the results for course_answers.py."""
    _ = (FOLDER / "results.json").write_text(json.dumps(RESULTS), encoding="utf-8")
