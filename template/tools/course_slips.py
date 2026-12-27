"""The typing slips of a person who does not program, in a Python exercise file.

A file that Python cannot read holds no exercise for the tool, so the learner is told the line and
what to change. A decimal comma outside brackets is read, as two numbers: it is named only after a
test failed. Each slip is a key of the `run` words (`slip_<kind>`) and the values it needs.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from typing import NamedTuple

# The quotes that a text editor or a phone puts in place of " and '.
CURLY = "\u201c\u201d\u201e\u201f\u00ab\u00bb\u2018\u2019\u201a\u201b\u2032\u2033"
TEXTS = re.compile(r""""[^"]*"|'[^']*'""")
# An x, Latin or Cyrillic (\u0445, \u0425), or the sign \u00d7 where `*` belongs.
TIMES = re.compile(
    r"\u00d7|[0-9)\]]\s*[xX\u0445\u0425]\s*[0-9(]|[\w)\]]\s+[xX\u0445\u0425]\s+[\w(]"
)
COMMA = re.compile(r"(?<![\w.,])([0-9]+),([0-9]+)")
UNIT = re.compile(
    r"(?<![\w.,])[0-9]+(?:[.,][0-9]+)?\s*(%(?=\s*$|\s*\))|[^\W\d_]+(?:[·⋅∙./-][^\W\d_]+)*)"
)
# Words that may stand after a number in code that Python reads.
AFTER_NUMBER = {"and", "or", "if", "else", "for", "in", "is", "not", "e", "j", "x", "\u0445"}


class Slip(NamedTuple):
    """One thing to change: the word key and what fills its gaps."""

    kind: str
    values: dict[str, str]


class Unreadable(NamedTuple):
    """The line where Python stopped reading a file, and what may be wrong there."""

    line: int
    text: str
    slips: list[Slip]


def comma_slip(found: re.Match[str]) -> Slip:
    """Return the slip of a number with a decimal comma."""
    return Slip("comma", {"wrong": found[0], "right": f"{found[1]}.{found[2]}"})


def slips(line: str, why: str) -> list[Slip]:
    """Return what a line that Python cannot read may hold."""
    quote = next((char for char in CURLY if f"'{char}'" in why), "")
    if quote:
        return [Slip("quotes", {"quote": quote})]
    code = TEXTS.sub('""', line).partition("#")[0]
    found: list[Slip] = []
    if TIMES.search(code):
        found.append(Slip("times", {}))
    unit = next((m[1] for m in UNIT.finditer(code) if m[1].lower() not in AFTER_NUMBER), "")
    if unit:
        found.append(Slip("unit", {"unit": unit}))
    comma = COMMA.search(code)
    if comma:
        found.append(comma_slip(comma))
    return found or [Slip("other", {"why": why})]


def unreadable(text: str) -> Unreadable | None:
    """Return where Python cannot read a file, or None when it can."""
    try:
        _ = ast.parse(text)
    except (SyntaxError, ValueError) as error:
        number = getattr(error, "lineno", None) or 1
        why = str(getattr(error, "msg", None) or error)
        lines = text.split("\n")
        line = lines[min(number, len(lines)) - 1] if lines else ""
        return Unreadable(number, line.strip(), slips(line, why))
    return None


def decimal_comma(text: str) -> tuple[int, Slip] | None:
    """Return the first `2,5` that stands outside all brackets, with its line."""
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (SyntaxError, tokenize.TokenError):
        return None
    depth = 0
    for at, token in enumerate(tokens):
        if token.type != tokenize.OP:
            continue
        depth += token.string in {"(", "[", "{"}
        depth -= token.string in {")", "]", "}"}
        if token.string != "," or depth or not 0 < at < len(tokens) - 1:
            continue
        before, after = tokens[at - 1], tokens[at + 1]
        together = before.end == token.start and token.end == after.start
        if together and before.type == after.type == tokenize.NUMBER:
            found = COMMA.fullmatch(f"{before.string},{after.string}")
            if found:
                return token.start[0], comma_slip(found)
    return None
