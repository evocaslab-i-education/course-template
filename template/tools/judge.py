"""Judge a learner's test: it must pass on a correct program and fail on several wrong ones.

A test file of an exercise lists the wrong programs, each with the mistake it makes. `judge` puts
every program in the place of the real one, runs the learner's test and says which mistake the test
did not notice. The first line of a message is short: `course.py check` shows only that line.

`read_sources_afresh` makes sure that the answer in the file is the one that is judged.
"""

from __future__ import annotations

import inspect
import linecache
import sys
import tempfile
import traceback
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, cast

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from types import ModuleType

# What makes a test fail. `pytest.raises` that sees no error ends with `pytest.fail.Exception`,
# which is not an `Exception`.
FAILURES = (Exception, pytest.fail.Exception)


def read_sources_afresh() -> None:
    """Let Python neither read nor write bytecode of the modules imported from now on.

    Python takes a cached file for current when the source has the same size and was saved in the
    same second. An answer changed from 20 to 30 at once would then be judged by the old text.
    `conftest.py` calls this before any file of a learner is imported.
    """
    sys.dont_write_bytecode = True
    # A folder that does not exist: bytecode from earlier runs is not found.
    sys.pycache_prefix = str(Path(tempfile.gettempdir()) / f"no-bytecode-{uuid.uuid4().hex}")


class Wrong[**P, R](NamedTuple):
    """A program with one mistake, and the mistake in words: "it ..."."""

    mistake: str
    program: Callable[P, R]


class Right[**P, R](NamedTuple):
    """Another program that keeps every promise, and how it differs in words: "it ..."."""

    difference: str
    program: Callable[P, R]


def written(module: ModuleType, name: str) -> Callable[..., None]:
    """Find the learner's test by its name: a function of the file, or a method of a test class."""
    __tracebackhide__ = True
    here = cast("dict[str, object]", vars(module))
    if callable(here.get(name)):
        return cast("Callable[..., None]", here[name])
    for owner in here.values():
        if not isinstance(owner, type) or not callable(getattr(owner, name, None)):
            continue
        if not owner.__name__.startswith("Test"):
            message = f"pytest skips this class, its name must start with Test: {owner.__name__}"
            raise AssertionError(message)
        return method(owner, name)
    message = f"There is no {name} in your file. The check looks for this name: keep it."
    raise AssertionError(message)


def method(owner: type, name: str) -> Callable[..., None]:
    """Return a function that runs one test of a class as pytest does: with a new object."""
    new = cast("Callable[[], object]", owner)

    def test(**arguments: object) -> None:
        item = new()
        prepare = cast("Callable[[], None] | None", getattr(item, "setup_method", None))
        if prepare:
            prepare()
        cast("Callable[..., None]", getattr(item, name))(**arguments)

    test.__module__ = owner.__module__
    bound = cast("Callable[..., None]", getattr(new(), name))
    setattr(test, "__signature__", inspect.signature(bound))  # noqa: B010 - unknown to the types
    setattr(test, "pytestmark", [*marks(owner), *marks(bound)])  # noqa: B010
    return test


def marks(item: object) -> list[pytest.Mark]:
    """Return the marks (`@pytest.mark...`) of a test or a class."""
    return cast("list[pytest.Mark]", getattr(item, "pytestmark", []))


def rows(test: Callable[..., None]) -> list[dict[str, object]]:
    """Return the arguments of each run that `parametrize` asks for; one empty row without it."""
    __tracebackhide__ = True
    found: list[dict[str, object]] = [{}]
    for mark in marks(test):
        if mark.name in {"skip", "skipif", "xfail"}:
            message = f"Your test is marked `{mark.name}`: nobody would learn that it fails."
            raise AssertionError(message)
        if mark.name == "parametrize":
            table = rows_of(mark)
            found = [{**row, **more} for row in found for more in table]
    if not found:
        message = "The table of your test is empty, so it checks nothing."
        raise AssertionError(message)
    return found


def rows_of(mark: pytest.Mark) -> list[dict[str, object]]:
    """Return the rows of one `parametrize`, each as names with values."""
    __tracebackhide__ = True
    given = {
        **dict(zip(("argnames", "argvalues"), mark.args, strict=False)),
        **cast("Mapping[str, object]", mark.kwargs),
    }
    columns = given["argnames"]
    if isinstance(columns, str):
        names = [name.strip() for name in columns.split(",") if name.strip()]
    else:
        names = list(cast("Sequence[str]", columns))
    # With one name in a plain text a row is the value itself.
    single = isinstance(columns, str) and len(names) == 1
    found: list[dict[str, object]] = []
    for row in cast("Sequence[object]", given["argvalues"]):
        if isinstance(row, type(pytest.param())):
            values = list(cast("Sequence[object]", row.values))
        else:
            values = [row] if single else list(cast("Sequence[object]", row))
        if len(values) != len(names):
            message = f"A row of your table has {len(values)} values for {len(names)} names: {row}"
            raise AssertionError(message)
        found.append(dict(zip(names, values, strict=True)))
    return found


def judge[**P, R](  # noqa: PLR0913 - the last four are rare and have names
    test: Callable[..., None],
    correct: Callable[P, R],
    wrong: Sequence[Wrong[P, R]],
    *,
    replaces: Callable[P, R] | None = None,
    tmp_path: Path | None = None,
    capsys: pytest.CaptureFixture[str] | None = None,
    also_right: Sequence[Right[P, R]] = (),
) -> None:
    """Judge a test function that calls the program by its name.

    The program is replaced in the module of the test, under each name it has there, and in its
    own module, so `from shop import price`, `... as cost` and `import shop` work. A test with
    `parametrize` runs once for each row and fails when one row fails. `replaces` is the program
    that the learner sees, when that one is not the correct one: a program with a bug to catch.

    With `tmp_path` the learner's test may ask for this fixture. Every run gets a new empty folder,
    and another one as the current folder, so a program that writes to a fixed name does no harm.
    With `capsys` it may read what was printed. `also_right` holds more programs that the test must
    accept: they keep the promise in another way, so a test that asks for more than that fails.
    """
    __tracebackhide__ = True
    table = rows(test)
    wanted = [
        name
        for name, item in inspect.signature(test).parameters.items()
        if name not in table[0] and cast("object", item.default) is inspect.Parameter.empty
    ]
    offered = [
        name for name, item in (("tmp_path", tmp_path), ("capsys", capsys)) if item is not None
    ]
    unknown = [item for item in wanted if item not in offered]
    if unknown:
        allowed = f"only the fixture {' or '.join(offered)}" if offered else "no fixture"
        message = f"Your test asks for {unknown[0]}; in this exercise it can have {allowed}."
        raise AssertionError(message)
    seen = replaces or correct
    name = seen.__name__
    module = sys.modules[test.__module__]
    places = [(sys.modules[seen.__module__], name)]
    names = cast("dict[str, object]", vars(module))
    places += [(module, other) for other, item in names.items() if item is seen]

    # What each run left in the current folder; the first run is the one of the correct program.
    left: list[list[str]] = []

    def run(program: Callable[P, R]) -> None:
        for row in table:
            run_row(program, row)

    def run_row(program: Callable[P, R], row: dict[str, object]) -> None:
        arguments = dict(row)
        if capsys is not None and "capsys" in wanted:
            # What an earlier run printed is not for this one.
            _ = capsys.readouterr()
            arguments["capsys"] = capsys
        with pytest.MonkeyPatch.context() as patch:
            for place, other in places:
                patch.setattr(place, other, program)
            if tmp_path is None:
                test(**arguments)
                return
            folders = Path(tempfile.mkdtemp(dir=tmp_path))
            own, current = folders / "tmp_path", folders / "current"
            own.mkdir()
            current.mkdir()
            patch.chdir(current)
            try:
                test(**arguments, **({"tmp_path": own} if "tmp_path" in wanted else {}))
            finally:
                left.append(sorted(item.name for item in current.iterdir()))

    judge_run(run, correct, wrong, name=name, also_right=also_right)
    if left and left[0]:
        message = f"Your test leaves a file outside tmp_path: {left[0][0]}"
        raise AssertionError(message)


def judge_run[**P, R](
    run: Callable[[Callable[P, R]], None],
    correct: Callable[P, R],
    wrong: Sequence[Wrong[P, R]],
    *,
    name: str = "",
    also_right: Sequence[Right[P, R]] = (),
) -> None:
    """Judge a check that takes the program: `run` fails when the check refuses the program."""
    __tracebackhide__ = True
    calls = 0

    def counted(*args: P.args, **kwargs: P.kwargs) -> R:
        nonlocal calls
        calls += 1
        return correct(*args, **kwargs)

    try:
        run(counted)
    except NotImplementedError:
        # The exercise is not written yet.
        raise
    except pytest.skip.Exception:
        message = "Your test skips itself, so it checks nothing."
        raise AssertionError(message) from None
    except FAILURES as error:
        message = f"Your test fails on a correct program: {reason(error)}"
        raise AssertionError(message) from None
    if not calls:
        shown = name or correct.__name__
        message = f"Your test never calls the program ({shown}), so it checks nothing."
        raise AssertionError(message)
    for item in also_right:
        try:
            run(item.program)
        except FAILURES as error:
            message = (
                f"Your test refuses a program that is right too: {item.difference}.\n"
                f"It fails at {reason(error)}"
            )
            raise AssertionError(message) from None
    missed = [item.mistake for item in wrong if passes(run, item.program)]
    if missed:
        caught = f"Caught: {len(wrong) - len(missed)} of {len(wrong)}."
        lines = [f"Your test passes on a wrong program: {missed[0]}. {caught}"]
        if len(missed) == len(wrong):
            lines.append("It noticed no mistake at all: does it compare the result with `assert`?")
        lines += [f"Also missed: {mistake}." for mistake in missed[1:]]
        raise AssertionError("\n".join(lines))


def passes[**P, R](run: Callable[[Callable[P, R]], None], program: Callable[P, R]) -> bool:
    """Say whether the check accepts a program."""
    try:
        run(program)
    except FAILURES:
        return False
    return True


def reason(error: BaseException) -> str:
    """Return the learner's line that failed, or the error when there is no such line."""
    for frame in reversed(traceback.extract_tb(error.__traceback__)):
        line = linecache.getline(frame.filename, frame.lineno or 0).strip()
        if line.startswith("assert "):
            return f"line {frame.lineno}, {line}"
    text = str(error) if type(error) is AssertionError else ""
    return (text or f"{type(error).__name__}: {error}").partition("\n")[0]
