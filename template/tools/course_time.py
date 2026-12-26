"""Reading rates, the count of words and code lines, and the range a time is shown as.

The rates stand here and nowhere else. Only the first is measured: Brysbaert, "How many words do we
read per minute?" (2019): adults read English non-fiction silently at about 238 words a minute.
Everything else is OUR OWN GUESS, not measured: technical text, Ukrainian, Russian and code lines.
"""

from __future__ import annotations

import re
from typing import NamedTuple

# Measured (Brysbaert 2019): English non-fiction prose, adults, words a minute.
PROSE_WPM = 238
# Guess: a lesson or a manual is read slower than prose.
TECHNICAL_FACTOR = 0.6
# Guess: the same for Ukrainian and Russian, whose words are longer. Another language counts as
# English.
LANGUAGE_FACTORS = {"en": 1.0, "uk": 0.85, "ru": 0.85}
# Guess: lines of code a minute, read with understanding.
CODE_LINES_PER_MINUTE = 12

# A fence of Markdown, also inside a quote or a list.
FENCE = re.compile(r"^[\s>]*(```|~~~)")
# The address of a link or an image: it is not read. Bounded: a fetched text may be anything.
LINK_TARGET = re.compile(r"\]\([^)\s]{0,1000}\)")
WORD = re.compile(r"[^\W_]+(?:['’\u02bc-][^\W_]+)*")  # noqa: RUF001 - the Ukrainian apostrophes
# A time is shown in steps of this many minutes.
STEP = 5


class Counted(NamedTuple):
    """How much there is to read."""

    words: int
    code: int


def count_words(text: str) -> int:
    """Return the number of words of a plain text."""
    return len(WORD.findall(text))


def without_comments(text: str) -> str:
    """Return a text without its HTML comments; in linear time, unlike a pattern."""
    first, *others = text.split("<!--")
    kept = [first]
    for part in others:
        _, end, rest = part.partition("-->")
        kept.append(rest if end else f"<!--{part}")
    return " ".join(kept)


def count_markdown(text: str) -> Counted:
    """Return the words of the prose and the lines of code of a Markdown text."""
    words, code, fence = 0, 0, ""
    for line in without_comments(text).split("\n"):
        mark = FENCE.match(line)
        if fence:
            if mark and mark.group(1) == fence:
                fence = ""
            elif line.strip(" >"):
                code += 1
        elif mark:
            fence = mark.group(1)
        else:
            words += count_words(LINK_TARGET.sub("]", line))
    return Counted(words, code)


def reading_minutes(counted: Counted, lang: str) -> float:
    """Return how long a technical text takes to read, in minutes."""
    rate = PROSE_WPM * TECHNICAL_FACTOR * LANGUAGE_FACTORS.get(lang, 1.0)
    return counted.words / rate + counted.code / CODE_LINES_PER_MINUTE


def span(minutes: float) -> tuple[int, int]:
    """Return the range of a time: about a fifth to each side, in steps of five minutes.

    A low end of 0 means "up to the high end".
    """
    whole = round(minutes)
    if whole < STEP:
        return 0, STEP
    low = max(STEP, whole * 4 // 5 // STEP * STEP)
    # The ceiling of `whole * 1.2` to a step, in whole numbers.
    high = -(-whole * 6 // (5 * STEP)) * STEP
    return low, max(high, low + STEP)
