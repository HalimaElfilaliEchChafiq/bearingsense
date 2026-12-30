"""Remaining-life targets and degradation stages."""

from __future__ import annotations

from typing import Literal

import numpy as np
from numpy.typing import NDArray

from bearingsense.data.catalog import WINDOW_PERIOD_S

Array = NDArray[np.float64]
Stage = Literal["healthy", "degrading", "critical"]


def remaining_life_s(n_windows: int) -> Array:
    """Seconds left at each window of a complete run-to-failure recording."""
    return (np.arange(n_windows, 0, -1, dtype=np.float64) - 1) * WINDOW_PERIOD_S
