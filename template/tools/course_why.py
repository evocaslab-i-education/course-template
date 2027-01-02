"""A pytest plugin: a test of an exercise that fails says why, in every language of the course.

The reason is the rule that the test checks, one sentence per language, on the test itself:

    @pytest.mark.why(uk="ціна не може бути від'ємною", en="a price is never below zero")

It stands under the error as `Чому: ...` and `Why: ...`, also when the learner's code crashes. The
conftest.py of every Python course loads this file, so a block that is copied to another course
keeps its reasons and `--strict-markers` knows the mark. `course.py mistakes` asks for the reasons.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest
from course_map import words

if TYPE_CHECKING:
    from collections.abc import Generator


def reasons(item: pytest.Item) -> list[str]:
    """Return the lines that say why a test fails, one per language."""
    mark = item.get_closest_marker("why")
    if mark is None:
        return []
    told = cast("dict[str, object]", mark.kwargs)
    return [
        f"{words('run', lang)['why']}: {' '.join(str(text).split())}" for lang, text in told.items()
    ]


def pytest_configure(config: pytest.Config) -> None:
    """Make the mark known."""
    config.addinivalue_line(
        "markers", "why(uk=..., en=...): the rule that a test of an exercise checks, per language"
    )


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Generator[None]:
    """Add the reasons to the error; an exercise that is not written yet needs none."""
    try:
        yield
    except NotImplementedError:
        raise
    except (Exception, pytest.fail.Exception) as error:
        lines = reasons(item)
        if lines and isinstance(error, pytest.fail.Exception) and not error.pytrace:
            # Without a traceback pytest prints the message alone, no notes.
            error.msg = "\n".join([error.msg or "", *lines])
        elif lines:
            error.add_note("\n".join(lines))
        raise
