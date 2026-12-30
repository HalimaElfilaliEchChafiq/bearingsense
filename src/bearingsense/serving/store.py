"""Load replayable assets from disk."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
from numpy.typing import NDArray

from bearingsense.data.recording import Floats, Recording
from bearingsense.features.spectrogram import log_spectrogram
from bearingsense.serving.timeline import Timeline

TRACE_POINTS: Final = 160
INT8_MAX: Final = 255


@dataclass(frozen=True, slots=True)
class Signals:
    """Display versions of the recording: extremes per pixel and scaled spectra."""

    low: NDArray[np.float16]
    high: NDArray[np.float16]
    spectra: NDArray[np.uint8]


def trace_extremes(signal: Floats, points: int = TRACE_POINTS) -> tuple[Any, Any]:
    """Minimum and maximum of each display column, so that no impulse disappears."""
    columns = signal[:, : signal.shape[1] // points * points].reshape(len(signal), points, -1)
    return columns.min(axis=2).astype(np.float16), columns.max(axis=2).astype(np.float16)


def display_signals(recording: Recording) -> Signals:
    """Reduce a recording to what the console draws."""
    low, high = trace_extremes(recording.horizontal)
    bands = log_spectrogram(recording)[:, 0]
    floor, ceiling = np.quantile(bands, [0.01, 0.999])
    scaled = np.clip((bands - floor) / (ceiling - floor + 1e-9), 0, 1) * INT8_MAX
    return Signals(low, high, scaled.astype(np.uint8))


@dataclass(frozen=True, slots=True)
class Asset:
    """One bearing ready to be shown."""

    timeline: Timeline
    signals: Signals
    now: int


def save_asset(folder: Path, asset: Asset) -> None:
    """Write one asset."""
    folder.mkdir(parents=True, exist_ok=True)
    name = asset.timeline.bearing_id
    payload = {"now": asset.now, "timeline": asset.timeline.model_dump()}
    (folder / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")
    np.savez_compressed(
        folder / f"{name}.npz",
        low=asset.signals.low,
        high=asset.signals.high,
        spectra=asset.signals.spectra,
    )


def load_assets(folder: Path) -> dict[str, Asset]:
    """Read every asset of a folder."""
    assets = {}
    for path in sorted(folder.glob("Bearing*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        timeline = Timeline.model_validate(payload["timeline"])
        with np.load(path.with_suffix(".npz"), allow_pickle=False) as arrays:
            signals = Signals(arrays["low"], arrays["high"], arrays["spectra"])
        if len(signals.low) != timeline.length:
            raise ValueError(f"{path.name}: signals and timeline have different lengths")
        assets[timeline.bearing_id] = Asset(timeline, signals, int(payload["now"]))
    return assets
