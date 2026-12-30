"""Checks applied to every assistant sentence before anyone sees it."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Final

NUMBER: Final = re.compile(r"\d+(?:[.,]\d+)*")
SPELLED: Final = re.compile(
    r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|"
    r"fifty|sixty|hundred|half|double[ds]?|triple[ds]?|twice|thrice)\b",
    re.IGNORECASE,
)
PART: Final = (
    r"(?:(?:outer|inner)[\s-]+(?:ring|race|raceway)s?|rac(?:e|eway)s?|rings?|balls?|rollers?|"
    r"rolling[\s-]+elements?|cages?|separators?|retainers?)"
)
NAMED_PART: Final = re.compile(rf"\b{PART}\b", re.IGNORECASE)
DISCLAIMER: Final = "The damaged part cannot be identified from this data."


def unsupported_numbers(text: str, allowed: Iterable[str]) -> list[str]:
    """Return numbers in the text that no fact or note contains."""
    known = {token for item in allowed for token in NUMBER.findall(item)}
    spelled = {match.lower() for item in allowed for match in SPELLED.findall(item)}
    return [token for token in NUMBER.findall(text) if token not in known] + [
        word for word in SPELLED.findall(text) if word.lower() not in spelled
    ]


def names_a_part(text: str) -> bool:
    """Return whether the text mentions a bearing part at all.

    The rule is stricter than "claims a part is damaged": wording that depends on nuance
    is not left to a language model.
    """
    return NAMED_PART.search(text) is not None
