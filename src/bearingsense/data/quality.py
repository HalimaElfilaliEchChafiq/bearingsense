"""Physically justified sensor checks.

Impulses are the signature of a damaged bearing, so amplitude alone never marks a sample as
bad. Only values a working accelerometer cannot produce are treated as glitches.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from bearingsense.data.recording import Floats, Recording, RecordingError

SENSOR_RANGE_G = 100.0
MAX_REPEATED_SAMPLES = 64
MAX_MISSING_FRACTION = 0.05


@dataclass(frozen=True, slots=True)
class QualityReport:
    """Result of the sensor checks for one recording."""

    bearing_id: str
    n_windows: int
    missing_samples: int
    out_of_range_samples: int
    flat_windows: int
    unusable_windows: int


def flat_line_mask(signal: Floats) -> NDArray[np.bool_]:
    """Mark windows holding one value for longer than a rotating machine can."""
    if signal.shape[1] <= MAX_REPEATED_SAMPLES:
        return np.zeros(signal.shape[0], dtype=np.bool_)
    changes = np.diff(signal, axis=1) != 0
    padded = np.concatenate(
        [np.zeros((len(signal), 1), np.int64), np.cumsum(changes, axis=1)], axis=1
    )
    span = padded[:, MAX_REPEATED_SAMPLES:] - padded[:, :-MAX_REPEATED_SAMPLES]
    return np.asarray((span == 0).any(axis=1), dtype=np.bool_)


def _repair_axis(signal: Floats) -> tuple[Floats, int, int, NDArray[np.bool_]]:
    missing = ~np.isfinite(signal)
    outside = np.abs(np.where(missing, 0, signal)) > SENSOR_RANGE_G
    bad = missing | outside
    unusable = bad.mean(axis=1) > MAX_MISSING_FRACTION
    repaired = signal.copy()
    positions = np.arange(signal.shape[1])
    for row in np.flatnonzero(bad.any(axis=1) & ~unusable):
        good = ~bad[row]
        repaired[row, bad[row]] = np.interp(positions[bad[row]], positions[good], signal[row, good])
    return repaired, int(missing.sum()), int(outside.sum()), unusable


def check_and_repair(recording: Recording) -> tuple[Recording, QualityReport]:
    """Interpolate short glitches; hold the last usable window where a window is lost.

    Holding the previous window keeps the clock intact and uses the past only. Windows lost
    before the first usable one are dropped: a bearing's own reference must be a real signal.
    """
    horizontal, missing_h, outside_h, lost_h = _repair_axis(recording.horizontal)
    vertical, missing_v, outside_v, lost_v = _repair_axis(recording.vertical)
    flat = flat_line_mask(np.nan_to_num(horizontal)) | flat_line_mask(np.nan_to_num(vertical))
    unusable = lost_h | lost_v | flat
    if unusable.any():
        source = np.maximum.accumulate(np.where(unusable, -1, np.arange(len(unusable))))
        if (source < 0).all():
            raise RecordingError(f"{recording.bearing_id}: no usable window")
        source = source[source >= 0]
        horizontal, vertical = horizontal[source], vertical[source]
    report = QualityReport(
        recording.bearing_id,
        recording.n_windows,
        missing_h + missing_v,
        outside_h + outside_v,
        int(flat.sum()),
        int(unusable.sum()),
    )
    temperature = recording.temperature[-len(horizontal) :]
    clean = Recording(recording.bearing_id, horizontal, vertical, temperature)
    return clean, report
