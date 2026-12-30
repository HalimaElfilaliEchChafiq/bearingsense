"""Prediction intervals calibrated on whole bearings.

Windows of one bearing are not independent, so each calibration bearing carries the same
total weight, however long it lived. With six calibration bearings no method can guarantee
90 % coverage for a new bearing without assumptions: the best distribution-free level is
6/7. The intervals are therefore checked empirically on held-out bearings and reported with
their own uncertainty.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float64]

MIN_LIFE_S = 10.0


def weighted_quantile(values: Array, weights: Array, level: float) -> float:
    """Smallest value whose cumulative weight reaches ``level``."""
    if values.size == 0:
        raise ValueError("Need at least one value")
    order = np.argsort(values)
    cumulative = np.cumsum(weights[order])
    position = int(np.searchsorted(cumulative, level * cumulative[-1] - 1e-12))
    return float(values[order][min(position, values.size - 1)])


@dataclass(frozen=True, slots=True)
class CalibrationSet:
    """Out-of-bearing predictions of one calibration bearing."""

    bearing_id: str
    actual_s: Array
    predicted_s: Array
    wear_detected: NDArray[np.bool_]

    @property
    def log_error(self) -> Array:
        """Signed log ratio of the truth to the prediction."""
        actual = np.log(np.maximum(self.actual_s, MIN_LIFE_S))
        result: Array = actual - np.log(np.maximum(self.predicted_s, MIN_LIFE_S))
        return result


class ConformalBand:
    """Asymmetric band in log life, separate before and after wear is detected.

    ``bias_correction`` recentres the point prediction by the weighted median error.
    """

    def __init__(self, level: float = 0.9) -> None:
        """Set the nominal coverage."""
        if not 0 < level < 1:
            raise ValueError("level must be between 0 and 1")
        self.level = level
        self.offsets: dict[bool, tuple[float, float]] = {}

    def fit(self, sets: Sequence[CalibrationSet]) -> ConformalBand:
        """Compute both tails from the calibration bearings."""
        if not sets:
            raise ValueError("Need at least one calibration bearing")
        tail = (1 - self.level) / 2
        for worn in (False, True):
            errors, weights = [], []
            for item in sets:
                chosen = item.log_error[item.wear_detected == worn]
                if chosen.size:
                    errors.append(chosen)
                    weights.append(np.full(chosen.size, 1 / chosen.size))
            if not errors:
                errors = [item.log_error for item in sets]
                weights = [np.full(e.size, 1 / e.size) for e in errors]
            pooled, weight = np.concatenate(errors), np.concatenate(weights)
            low = -weighted_quantile(-pooled, weight, 1 - tail)
            high = weighted_quantile(pooled, weight, 1 - tail)
            self.offsets[worn] = (min(low, 0.0), max(high, 0.0))
        return self

    def interval(self, predicted_s: Array, wear_detected: NDArray[np.bool_]) -> tuple[Array, Array]:
        """Return the lower and upper remaining life at each window."""
        if not self.offsets:
            raise RuntimeError("Call fit before interval")
        low = np.where(wear_detected, self.offsets[True][0], self.offsets[False][0])
        high = np.where(wear_detected, self.offsets[True][1], self.offsets[False][1])
        return predicted_s * np.exp(low), predicted_s * np.exp(high)
