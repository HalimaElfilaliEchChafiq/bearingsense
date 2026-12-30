"""Official PHM 2012 score.

Source: IEEE PHM 2012 Prognostic Challenge document, section 5.1, equations 1 to 3.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike, NDArray

Array = NDArray[np.float64]

LATE_SCALE = 5.0
EARLY_SCALE = 20.0


def percent_error(actual_s: ArrayLike, predicted_s: ArrayLike) -> Array:
    """Percent error, positive when the prediction is early (too short)."""
    actual = np.asarray(actual_s, dtype=np.float64)
    if np.any(actual <= 0):
        raise ValueError("Actual remaining life must be positive")
    result: Array = 100.0 * (actual - np.asarray(predicted_s, dtype=np.float64)) / actual
    return result


def accuracy(actual_s: ArrayLike, predicted_s: ArrayLike) -> Array:
    """Score of each prediction in [0, 1]; late predictions are punished more."""
    error = percent_error(actual_s, predicted_s)
    exponent = np.where(error <= 0, -error / LATE_SCALE, error / EARLY_SCALE)
    result: Array = np.exp(np.log(0.5) * exponent)
    return result


def phm_score(actual_s: ArrayLike, predicted_s: ArrayLike) -> float:
    """Mean accuracy over all predictions."""
    return float(np.mean(accuracy(actual_s, predicted_s)))
