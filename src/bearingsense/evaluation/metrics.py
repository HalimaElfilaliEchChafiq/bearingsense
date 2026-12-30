"""Metrics computed bearing by bearing."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from numpy.typing import NDArray

from bearingsense.data.catalog import WINDOW_PERIOD_S
from bearingsense.evaluation.score import accuracy

Array = NDArray[np.float64]

CUTOFF_FRACTIONS = tuple(np.linspace(0.5, 0.95, 10).round(3).tolist())
USEFUL_WARNING = (0.10, 0.50)


@dataclass(frozen=True, slots=True)
class BearingMetrics:
    """Errors of one model on one held-out bearing."""

    bearing_id: str
    score: float
    rmse_life_fraction: float
    median_absolute_log_error: float

    def as_dict(self) -> dict[str, float | str]:
        """Return a plain dictionary."""
        return asdict(self)


def cutoff_windows(n_windows: int) -> NDArray[np.int64]:
    """Moments at which a complete life is scored, mimicking the challenge cut-offs."""
    index = np.round(np.asarray(CUTOFF_FRACTIONS) * (n_windows - 1)).astype(np.int64)
    return np.unique(np.clip(index, 0, max(n_windows - 2, 0)))


def evaluate_life(bearing_id: str, actual_s: Array, predicted_s: Array) -> BearingMetrics:
    """Score a complete life."""
    moments = cutoff_windows(len(actual_s))
    total = len(actual_s) * WINDOW_PERIOD_S
    second_half = slice(len(actual_s) // 2, -1)
    capped = np.minimum(predicted_s, 2 * total)
    error = (capped - actual_s)[second_half] / total
    ratio = np.log(np.maximum(predicted_s, 1)[moments]) - np.log(actual_s[moments])
    return BearingMetrics(
        bearing_id,
        float(accuracy(actual_s[moments], predicted_s[moments]).mean()),
        float(np.sqrt(np.mean(error**2))),
        float(np.median(np.abs(ratio))),
    )


def warning_outcome(alert_window: int | None, n_windows: int) -> str:
    """Classify an alert as useful, early, late or missed.

    A useful alert leaves between 10 % and 50 % of the total life before failure.
    """
    if alert_window is None or alert_window >= n_windows:
        return "missed"
    left = (n_windows - 1 - alert_window) / n_windows
    if left > USEFUL_WARNING[1]:
        return "early"
    return "useful" if left >= USEFUL_WARNING[0] else "late"
