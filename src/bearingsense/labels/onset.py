"""Health indicator and causal detection of the first sign of wear."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import polars as pl
from numpy.typing import NDArray

from bearingsense.features.signal import EPS
from bearingsense.features.trend import ema, expanding_baseline

Array = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class OnsetConfig:
    """Parameters of the detector, chosen on the learning bearings only."""

    baseline_windows: int = 60
    smoothing_span: float = 8.0
    sigmas: float = 5.0
    min_rise: float = 0.15
    persistence: int = 5


def health_indicator(features: pl.DataFrame, config: OnsetConfig) -> Array:
    """Smoothed log vibration energy relative to the bearing's own early behaviour.

    Zero means "as at the start"; 0.69 means the vibration level has doubled.
    """
    energy = features["h_rms"].to_numpy() ** 2 + features["v_rms"].to_numpy() ** 2
    level = 0.5 * np.log(energy + EPS)
    mean, _ = expanding_baseline(level, config.baseline_windows)
    return ema(level - mean, config.smoothing_span)


def threshold(indicator: Array, config: OnsetConfig) -> Array:
    """Alarm level at each moment, from the healthy period seen so far."""
    mean, std = expanding_baseline(indicator, config.baseline_windows)
    result: Array = mean + np.maximum(config.sigmas * std, config.min_rise)
    return result


def detect_onset(indicator: Array, config: OnsetConfig) -> int | None:
    """Return the first window at which wear is declared, or ``None``.

    Wear is declared once the indicator has stayed above its threshold for
    ``persistence`` consecutive windows after the baseline period.
    """
    above = indicator > threshold(indicator, config)
    above[: config.baseline_windows] = False
    run = 0
    for index, exceeded in enumerate(above):
        run = run + 1 if exceeded else 0
        if run >= config.persistence:
            return index
    return None
