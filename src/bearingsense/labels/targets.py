"""Remaining-life targets and degradation stages."""

from __future__ import annotations

from typing import Literal

import numpy as np
from numpy.typing import NDArray

from bearingsense.data.catalog import WINDOW_PERIOD_S

Array = NDArray[np.float64]
Stage = Literal["healthy", "degrading", "critical"]

CRITICAL_FRACTION = 0.3


def remaining_life_s(n_windows: int) -> Array:
    """Seconds left at each window of a complete run-to-failure recording."""
    return (np.arange(n_windows, 0, -1, dtype=np.float64) - 1) * WINDOW_PERIOD_S


def piecewise_life(n_windows: int, onset: int | None) -> Array:
    """Normalised remaining life: 1 until wear starts, then linear down to 0."""
    if n_windows < 1:
        return np.empty(0)
    if onset is None or onset >= n_windows - 1:
        target = np.ones(n_windows)
        target[-1] = 0.0
        return target
    index = np.arange(n_windows, dtype=np.float64)
    return np.clip((n_windows - 1 - index) / (n_windows - 1 - onset), 0.0, 1.0)


def stage_of(wear_detected: bool, life_fraction: float) -> Stage:
    """Name the degradation stage from the detector and the normalised life."""
    if not wear_detected:
        return "healthy"
    return "critical" if life_fraction <= CRITICAL_FRACTION else "degrading"
