"""Log-frequency spectrograms: one compact spectrum per window for the CNN and the console."""

from __future__ import annotations

from typing import Final

import numpy as np
from numpy.typing import NDArray

from bearingsense.data.catalog import SAMPLE_RATE_HZ
from bearingsense.data.recording import Recording
from bearingsense.features.signal import BATCH_WINDOWS, EPS, power_spectrum

SPECTROGRAM_BANDS: Final = 64
LOWEST_HZ: Final = 20.0


def band_edges(bands: int = SPECTROGRAM_BANDS) -> NDArray[np.float64]:
    """Logarithmically spaced band edges from the lowest line to Nyquist."""
    return np.geomspace(LOWEST_HZ, SAMPLE_RATE_HZ / 2, bands + 1)


def band_matrix(frequencies: NDArray[np.float64], bands: int) -> NDArray[np.float64]:
    """Triangular averaging weights from spectral lines to bands; each row sums to one."""
    edges = np.log(band_edges(bands))
    centres = (edges[:-1] + edges[1:]) / 2
    width = edges[1] - edges[0]
    position = np.log(np.maximum(frequencies, 1.0))
    weights = np.maximum(1 - np.abs(position[None, :] - centres[:, None]) / width, 0)
    empty = weights.sum(axis=1) == 0
    nearest = np.abs(position[None, :] - centres[:, None]).argmin(axis=1)
    weights[empty, nearest[empty]] = 1
    result: NDArray[np.float64] = weights / weights.sum(axis=1, keepdims=True)
    return result


def log_spectrogram(recording: Recording, bands: int = SPECTROGRAM_BANDS) -> NDArray[np.float32]:
    """Return log power with shape ``(windows, 2 axes, bands)``."""
    out = np.empty((recording.n_windows, 2, bands), dtype=np.float32)
    weights: NDArray[np.float64] | None = None
    for start in range(0, recording.n_windows, BATCH_WINDOWS):
        rows = slice(start, start + BATCH_WINDOWS)
        for axis, signal in enumerate((recording.horizontal, recording.vertical)):
            frequencies, power = power_spectrum(signal[rows].astype(np.float64))
            if weights is None:
                weights = band_matrix(frequencies, bands)
            out[rows, axis] = np.log(power @ weights.T + EPS)
    return out
