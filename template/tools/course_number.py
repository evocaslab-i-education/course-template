# ruff: noqa: RUF001 - the look-alike letters are the point
"""How a typed answer is read, for tasks and quizzes; the page scripts read it the same way."""

from __future__ import annotations

import re
import unicodedata

# Cyrillic letters that look like Latin ones: a Ukrainian keyboard types them by mistake.
LOOKALIKE = str.maketrans("авекмнорстухіАВЕКМНОРСТУХІ", "abekmhopctyxiABEKMHOPCTYXI")
APOSTROPHES = str.maketrans({"’": "'", "ʼ": "'", "‘": "'"})
# Python and JavaScript name the same white space differently; this list is in both.
SPACE = re.compile("[ \t\r\n\u00a0\u202f\u2009]+")
# A number as typed (`-3`, `+2`, `1 000,5`, `.5`, `300.`), then anything that does not start with a
# digit: the unit.
TYPED = re.compile(r"([+-]?(?:[0-9]+(?: [0-9]{3})*(?:[.,][0-9]*)?|[.,][0-9]+)) ?([^0-9 ].*)?")


def normal(value: object) -> str:
    """Return an answer as it is compared: no case, spaces or look-alike letters."""
    text = unicodedata.normalize("NFC", str(value))
    text = SPACE.sub(" ", text).strip(" ").lower()
    return text.translate(LOOKALIKE).translate(APOSTROPHES)


# `1,500`: one and a half, or fifteen hundred in English. Both are accepted.
THOUSANDS = re.compile(r"-?[1-9][0-9]{0,2},[0-9]{3}")


def readings(value: object) -> list[float]:
    """Return every number that a typed text may mean."""
    number = quantity(value)[0]
    if number is None:
        return []
    text = SPACE.sub(" ", str(value)).replace("\u2212", "-").strip(" ")
    found = THOUSANDS.match(text)
    whole = [float(found[0].replace(",", ""))] if found else []
    return [number, *whole]


def split(value: object) -> tuple[float | None, str]:
    """Return the number a person typed (`1 000,5 Wh`) and the unit after it, as typed."""
    text = SPACE.sub(" ", unicodedata.normalize("NFC", str(value))).strip(" ")
    text = text.replace("\u2212", "-")
    found = TYPED.fullmatch(text)
    if not found:
        return None, ""
    return float(found[1].replace(" ", "").replace(",", ".")), found[2] or ""


def bare(unit: str) -> str:
    """Return a unit without spaces, multiplication dots, the last stop or look-alike letters."""
    text = re.sub(r"[\s·⋅∙*]", "", unicodedata.normalize("NFC", unit))
    return text.removesuffix(".").translate(LOOKALIKE)


def quantity(value: object) -> tuple[float | None, str]:
    """Return the typed number and its unit as a task compares it."""
    number, unit = split(value)
    return number, normal(unit).rstrip(".")
