"""Causal model inputs derived from window features."""

from __future__ import annotations

from typing import Final

import numpy as np
from numpy.typing import NDArray

from bearingsense.features.signal import EPS
from bearingsense.features.trend import ema, relative_to_start, trailing_slope
from bearingsense.models.base import Run

Array = NDArray[np.float64]

LOG_FEATURES: Final = (
    "rms", "peak", "envelope_bpfo_1", "envelope_bpfi_1", "envelope_bsf_1",
)  # fmt: skip
PLAIN_FEATURES: Final = (
    "kurtosis", "crest", "spectral_entropy", "spectral_kurtosis",
    *(f"wavelet_{i}" for i in range(8)),
)  # fmt: skip
SMOOTHING: Final = 12.0
SLOPE_WINDOWS: Final = (30, 120)
CENTROID_SCALE_HZ: Final = 1_000.0


def base_series(run: Run) -> tuple[Array, list[str]]:
    """Smoothed features measured from the bearing's own start."""
    columns, names = [], []
    for axis in ("h", "v"):
        for name in LOG_FEATURES:
            columns.append(np.log(run.features[f"{axis}_{name}"].to_numpy() + EPS))
            names.append(f"{axis}_{name}")
        for name in PLAIN_FEATURES:
            columns.append(run.features[f"{axis}_{name}"].to_numpy())
            names.append(f"{axis}_{name}")
        columns.append(run.features[f"{axis}_centroid_hz"].to_numpy() / CENTROID_SCALE_HZ)
        names.append(f"{axis}_centroid")
    kurtosis = [i for i, name in enumerate(names) if name.endswith("kurtosis")]
    values = np.stack(columns, axis=1)
    values[:, kurtosis] = np.arcsinh(values[:, kurtosis])
    return relative_to_start(ema(values, SMOOTHING)), names


def tabular(run: Run) -> tuple[Array, list[str]]:
    """Build the tree-model inputs: levels, slopes, age and operating condition."""
    base, names = base_series(run)
    indicator = run.indicator
    context = {
        "log_age": np.log1p(np.arange(len(run), dtype=np.float64)),
        "log_since_onset": np.log1p(run.since_onset),
        "wear_detected": (run.since_onset > 0).astype(np.float64),
        "indicator": indicator,
        "indicator_peak": np.maximum.accumulate(indicator),
        "speed": np.full(len(run), run.condition.speed_rpm / 1000),
        "load": np.full(len(run), run.condition.load_n / 1000),
    }
    blocks = [base]
    labels = [f"{name}_level" for name in names]
    core = [i for i, name in enumerate(names) if name.endswith(("_rms", "_kurtosis", "bpfo_1"))]
    for windows in SLOPE_WINDOWS:
        blocks.append(trailing_slope(base[:, core], windows) * windows)
        labels += [f"{names[i]}_slope_{windows}" for i in core]
        context[f"indicator_slope_{windows}"] = trailing_slope(indicator, windows) * windows
    return np.column_stack([*blocks, *context.values()]), labels + list(context)
