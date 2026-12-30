"""Checks applied to every assistant sentence before anyone sees it."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Final

WORDS: Final = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13",
    "fourteen": "14", "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18",
    "nineteen": "19", "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50",
    "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90",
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
    r"\b(?:can|will|could|may) (?:still |safely |keep |continue to )*"
    r"(?:run|running|last|operate|operating|continue)\b"
    r"|\b(?:is|are|be|remains?) (?:still )?safe\b|\bsafe(?:ly)? to\b"
    r"|\bno (?:need|reason|rush|hurry) to\b"
    r"|\b(?:need not|needn't|do not need to|don't need to) stop\b",
    re.IGNORECASE,
)
# "The data does not show how long it can run": the negation is about knowing, not about running.
UNPROVEN: Final = re.compile(
    r"(?:\b(?:not|cannot|never|no)\b|n't\b)[^.;:]*?\b(?:show|say|know|tell|prove|determine|state|"
    r"indicate|guarantee|confirm|predict|specify|provide|establish|data|facts?|measurements?|"
    r"information|evidence)\b[^.;:]*$"
    r"|\b(?:unknown|unclear|uncertain)\b[^.;:]*$|\bnot (?:be )?$",
    re.IGNORECASE,
)
DURATIONS: Final = frozenset({"life", "life_low", "life_high", "running_time", "since_onset"})
LIVES: Final = frozenset({"life", "life_low", "life_high"})
# Words before a duration that say which measurement it is. The nearest one counts.
MEANING: Final = (
    (re.compile(r"\b(?:lower|low|lowest|shortest|minimum|at least|between|from)\b", re.I),
     frozenset({"life_low"})),
    (re.compile(r"\b(?:upper|high|highest|longest|maximum|at most|up to)\b", re.I),
     frozenset({"life_high"})),
    (re.compile(r"\bmost[\s-]likely\b", re.I), frozenset({"life"})),
    (re.compile(r"\b(?:running time|has run|been running|has operated)\b", re.I),
     frozenset({"running_time"})),
    (re.compile(r"\b(?:detected|wear began|wear started|for the last|in the last)\b", re.I),
     frozenset({"since_onset"})),
)  # fmt: skip
AGO: Final = re.compile(r"\s*(?:ago|earlier)\b", re.IGNORECASE)
LEFT: Final = re.compile(r"\s*(?:is |are |of )?(?:left|remain)", re.IGNORECASE)
RANGE: Final = re.compile(r"\b(?:between|from)\b", re.IGNORECASE)
YES: Final = re.compile(r"\s*yes\b", re.IGNORECASE)
DISCLAIMER: Final = "The damaged part cannot be identified from this data."


def located(text: str) -> list[tuple[str, int, int]]:
    """Find each quantity of a text, with its place."""
    found: list[str] = []
    places: list[tuple[int, int]] = []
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
            places[-1] = (places[-1][0], match.end())
        else:
            found.append(f"{number} {unit}".strip())
            places.append((match.start(), match.end()))
        end = match.end()
    return [(quantity, *place) for quantity, place in zip(found, places, strict=True)]


def quantities(text: str) -> list[str]:
    """List the numbers of a text with their units, so that 52 min never passes for 52 h."""
    return [quantity for quantity, _, _ in located(text)]


def _meaning(before: str, after: str) -> frozenset[str]:
    """Return the measurements that the words around a duration can refer to."""
    if AGO.match(after):
        return frozenset({"since_onset"})
    cues = [(m.end(), ids) for pattern, ids in MEANING for m in pattern.finditer(before)]
    nearest = max(cues, key=lambda cue: cue[0])[1] if cues else DURATIONS
    # "Detected 38 min" and "52 min left" both name their measurement, before or after.
    return nearest & LIVES or LIVES if LEFT.match(after) else nearest


def swapped_values(text: str, values: Mapping[str, str]) -> list[str]:
    """Return the durations that belong to another measurement than the words say."""
    owners: dict[str, set[str]] = {}
    for name, value in values.items():
        if name in DURATIONS:
            owners.setdefault(value, set()).add(name)
    wrong, end, ranged = [], 0, False
    for quantity, start, stop in located(text):
        before = re.split(r"[.;]", text[end:start])[-1]
        if quantity in owners:
            joined = ranged and before.strip().lower() in {"and", "to"}
            meant = frozenset({"life_high"}) if joined else _meaning(before, text[stop:])
            if not owners[quantity] & meant:
                wrong.append(quantity)
            ranged = RANGE.search(before) is not None
        end = stop
    return wrong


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
    return any(not UNPROVEN.search(text[: match.start()]) for match in PROMISE.finditer(text))
