"""Causal trends: every value at time t uses windows up to t and nothing after."""

from __future__ import annotations

from typing import Final

import numpy as np
from numpy.typing import NDArray
from scipy.signal import lfilter

Array = NDArray[np.float64]

BASELINE_WINDOWS: Final = 60
MIN_SCALE: Final = 1e-3


def ema(values: Array, span: float) -> Array:
    """Exponential moving average along the first axis, started at the first value."""
    if len(values) == 0:
        return values.copy()
    alpha = 2.0 / (span + 1.0)
    initial = (1.0 - alpha) * values[:1]
    smoothed, _ = lfilter([alpha], [1.0, alpha - 1.0], values, axis=0, zi=initial)
    result: Array = smoothed
    return result


def expanding_baseline(values: Array, windows: int = BASELINE_WINDOWS) -> tuple[Array, Array]:
    """Mean and standard deviation of the first windows, as known at each moment.

    During the first ``windows`` rows the statistics grow with the data; afterwards they
    are frozen.
    """
    rows = np.minimum(np.arange(1, len(values) + 1), windows)
    counts = rows.reshape((-1,) + (1,) * (values.ndim - 1)).astype(np.float64)
    mean = np.cumsum(values, axis=0)[rows - 1] / counts
    second = np.cumsum(values**2, axis=0)[rows - 1] / counts
    std = np.sqrt(np.maximum(second - mean**2, 0.0))
    return mean, std


def relative_to_start(values: Array, windows: int = BASELINE_WINDOWS) -> Array:
    """Distance from the bearing's own early behaviour, in the units of the input."""
    mean, _ = expanding_baseline(values, windows)
    result: Array = values - mean
    return result


def trailing_slope(values: Array, windows: int) -> Array:
    """Least-squares slope per window over the trailing ``windows`` rows."""
    n = len(values)
    index = np.arange(n, dtype=np.float64)
    trailing = values.reshape(n, -1)
    out = np.zeros_like(trailing)
    if n > 1:
        zero = np.zeros((1, trailing.shape[1]))
        cum_y = np.concatenate([zero, np.cumsum(trailing, axis=0)])
        cum_iy = np.concatenate([zero, np.cumsum(trailing * index[:, None], axis=0)])
        length = np.minimum(np.arange(1, n + 1), windows).astype(np.float64)
        start = np.arange(1, n + 1) - length.astype(int)
        sum_y = cum_y[1:] - cum_y[start]
        sum_iy = cum_iy[1:] - cum_iy[start]
        mean_i = (index + start) / 2
        spread = length * (length**2 - 1) / 12
        valid = length > 1
        out[valid] = ((sum_iy - mean_i[:, None] * sum_y)[valid]) / spread[valid][:, None]
    result: Array = out.reshape(values.shape)
    return result
