"""Build and load feature tables, one per bearing."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import polars as pl
from joblib import Parallel, delayed

from bearingsense.data.recording import Recording, RecordingError
from bearingsense.features.signal import extract
from bearingsense.features.spectrogram import log_spectrogram


def _build_one(source: Path, destination: Path) -> tuple[str, int, int]:
    recording = Recording.load(source)
    bands = log_spectrogram(recording).reshape(recording.n_windows, -1)
    frame = extract(recording).with_columns(
        **{f"band_{index:03d}": bands[:, index] for index in range(bands.shape[1])}
    )
    frame.write_parquet(destination)
    return source.stem, frame.height, frame.width


def build_all(
    recordings_dir: Path, features_dir: Path, jobs: int = 6
) -> list[tuple[str, int, int]]:
    """Extract features of every recording in parallel; return name, rows and columns."""
    sources = sorted(recordings_dir.glob("Bearing*.parquet"), key=lambda p: -p.stat().st_size)
    if not sources:
        raise RecordingError(f"No recordings in {recordings_dir}. Run `bearingsense data prepare`.")
    features_dir.mkdir(parents=True, exist_ok=True)
    result: list[tuple[str, int, int]] = Parallel(n_jobs=jobs)(
        delayed(_build_one)(source, features_dir / source.name) for source in sources
    )
    return sorted(result)


def load_features(features_dir: Path, bearings: Iterable[str]) -> dict[str, pl.DataFrame]:
    """Load feature tables by bearing."""
    frames = {}
    for bearing in bearings:
        path = features_dir / f"{bearing}.parquet"
        if not path.exists():
            raise RecordingError(f"No features at {path}. Run `bearingsense features build`.")
        frames[bearing] = pl.read_parquet(path)
    return frames
