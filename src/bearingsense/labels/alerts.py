"""Alert rules, compared on the learning bearings before the test set is opened."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray

from bearingsense.features.trend import ema

Array = NDArray[np.float64]
Mask = NDArray[np.bool_]

FIXED_LIMIT_G: Final = 1.25


@dataclass(frozen=True, slots=True)
class AlertConfig:
    """Alert once wear is detected and the predicted life stays under a limit."""

    life_limit_s: float = 2400.0
    persistence: int = 5


def first_sustained(condition: Mask, persistence: int) -> int | None:
    """Return the first row at which a condition has held for ``persistence`` rows."""
    run = 0
    for index, holds in enumerate(condition):
        run = run + 1 if holds else 0
        if run >= persistence:
            return index
    return None


def life_alert(predicted_s: Array, wear_detected: Mask, config: AlertConfig) -> int | None:
    """Alert of the product: wear detected and little life left."""
    return first_sustained(wear_detected & (predicted_s <= config.life_limit_s), config.persistence)


def fixed_threshold_alert(
    rms_g: Array, limit_g: float = FIXED_LIMIT_G, persistence: int = 5
) -> int | None:
    """Return the alert of a fixed vibration limit, identical for every machine."""
    return first_sustained(ema(rms_g, 8.0) > limit_g, persistence)
