"""Checks applied to every assistant sentence before anyone sees it."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Final

WORDS: Final = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "fifteen": "15",
    "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50", "sixty": "60",
    "hundred": "100", "thousand": "1000",
}  # fmt: skip
UNITS: Final = {
    "h": "h", "hour": "h", "hr": "h", "min": "min", "minute": "min", "s": "s", "sec": "s",
    "second": "s", "day": "day", "week": "week", "month": "month", "year": "year",
    "%": "%", "percent": "%", "times": "times", "time": "times", "x": "times", "\u00d7": "times",
    "g": "g", "rpm": "rpm", "hz": "hz",
}  # fmt: skip
_UNIT: Final = "|".join(sorted((re.escape(unit) for unit in UNITS), key=len, reverse=True))
QUANTITY: Final = re.compile(
    rf"(?P<digits>\d+(?:[.,]\d+)*)(?:[\s-]*(?P<unit>{_UNIT})s?(?![a-z]))?"
    rf"|\b(?P<word>{'|'.join(WORDS)})\b(?:[\s-]+(?P<word_unit>{_UNIT})s?(?![a-z]))?",
    re.IGNORECASE,
)
_SPAN: Final = r"(?:minute|hour|day|week|month|year)"
VAGUE: Final = re.compile(
    rf"\b(?:half|double[ds]?|triple[ds]?|twice|thrice|dozens?"
    rf"|(?:an?|a few|few|several|many|a couple of) {_SPAN}s?"
    rf"|(?:within|for|in|only) {_SPAN}s)\b",
    re.IGNORECASE,
)
BEARING_NAME: Final = re.compile(r"\bbearing\s?\d[_-]\d\b", re.IGNORECASE)
PART: Final = (
    r"(?:(?:outer|inner)[\s-]+(?:ring|race|raceway)s?|rac(?:e|eway)s?|rings?|balls?|rollers?|"
    r"rolling[\s-]+elements?|cages?|separators?|retainers?)"
)
NAMED_PART: Final = re.compile(rf"\b{PART}\b", re.IGNORECASE)
ADMITS: Final = re.compile(r"\b(?:not|no|cannot|unknown|unavailable)\b|n't\b", re.IGNORECASE)
PROMISE: Final = re.compile(
    r"\b(?:can|will|could) (?:still |safely |keep )*(?:run|running|last|operate|continue)\b",
    re.IGNORECASE,
)
YES: Final = re.compile(r"\s*yes\b", re.IGNORECASE)
DISCLAIMER: Final = "The damaged part cannot be identified from this data."


def quantities(text: str) -> list[str]:
    """List the numbers of a text with their units, so that 52 min never passes for 52 h."""
    found: list[str] = []
    end = -1
    for match in QUANTITY.finditer(text):
        unit = UNITS.get((match["unit"] or match["word_unit"] or "").lower(), "")
        if match["word"]:
            if match["word"].lower() == "one" and not unit:
                continue
            number = WORDS[match["word"].lower()]
        else:
            number = match["digits"]
        between = text[end : match.start()].strip().lower() if end >= 0 else None
        if unit == "min" and found and found[-1].endswith(" h") and between in ("", "and"):
            found[-1] += f" {int(number):02d} min" if number.isdigit() else f" {number} min"
        else:
            found.append(f"{number} {unit}".strip())
        end = match.end()
    return found


def unsupported_numbers(text: str, allowed: Iterable[str]) -> list[str]:
    """Return the quantities of a text that none of the allowed values contains."""
    known = {quantity for value in allowed for quantity in quantities(value)}
    plain = BEARING_NAME.sub("", text)
    return [quantity for quantity in quantities(plain) if quantity not in known] + [
        match.group(0) for match in VAGUE.finditer(plain)
    ]


def admits_ignorance(text: str) -> bool:
    """Return whether a sentence says that something is not known."""
    return ADMITS.search(text) is not None


def names_a_part(text: str) -> bool:
    """Return whether the text mentions a bearing part at all.

    The rule is stricter than "claims a part is damaged": wording that depends on nuance
    is not left to a language model.
    """
    return NAMED_PART.search(text) is not None


def promises(text: str) -> bool:
    """Return whether a sentence promises a running time, or answers a plain yes.

    A time left is an estimate, and the measurements never prove what a "yes" would claim.
    """
    if YES.match(text):
        return True
    return PROMISE.search(text) is not None and not admits_ignorance(text)
