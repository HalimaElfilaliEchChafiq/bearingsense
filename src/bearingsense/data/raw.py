"""Read the raw CSV snapshots of the challenge."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import polars as pl

from bearingsense.data.catalog import WINDOW_PERIOD_S, WINDOW_SAMPLES
from bearingsense.data.recording import Floats, Recording, RecordingError

ACCELERATION_COLUMNS = 6
SEPARATORS = (",", ";", "\t")
SECONDS_PER_MINUTE = 60


def detect_separator(path: Path) -> str:
    """Return the column separator used by a raw file.

    Some folders of the original release use ``;`` where the others use ``,``.
    """
    with path.open(encoding="ascii", errors="replace") as handle:
        first_line = handle.readline()
    counts = {separator: first_line.count(separator) for separator in SEPARATORS}
    best = max(counts, key=lambda separator: counts[separator])
    if counts[best] == 0:
        raise RecordingError(f"{path}: no known column separator in {first_line!r}")
    return best


def _file_index(path: Path) -> int:
    return int(path.stem.split("_")[1])


def _read_columns(path: Path, separator: str, columns: list[int]) -> Floats:
    frame = pl.read_csv(
        path, has_header=False, separator=separator, columns=columns, infer_schema_length=0
    )
    values = frame.select(pl.all().str.strip_chars().cast(pl.Float32, strict=False)).to_numpy()
    return np.asarray(values, dtype=np.float32)


def read_folder(folder: Path) -> Recording:
    """Read every snapshot of one bearing folder in time order."""
    files = sorted(folder.glob("acc_*.csv"), key=_file_index)
    if not files:
        raise RecordingError(f"No acc_*.csv files in {folder}. Check the download.")
    separator = detect_separator(files[0])
    signals = np.full((len(files), WINDOW_SAMPLES, 2), np.nan, dtype=np.float32)
    axes = [ACCELERATION_COLUMNS - 2, ACCELERATION_COLUMNS - 1]
    for row, path in enumerate(files):
        values = _read_columns(path, separator, axes)
        length = min(len(values), WINDOW_SAMPLES)
        signals[row, :length] = values[:length]
    return Recording(
        folder.name, signals[:, :, 0], signals[:, :, 1], _read_temperature(folder, len(files))
    )


def _read_temperature(folder: Path, n_windows: int) -> Floats:
    """Align the minute files with the snapshots, using only completed minutes."""
    temperature = np.full(n_windows, np.nan, dtype=np.float32)
    files = sorted(folder.glob("temp_*.csv"), key=_file_index)
    if not files:
        return temperature
    separator = detect_separator(files[0])
    width = files[0].read_text(encoding="ascii", errors="replace").split("\n", 1)[0]
    last_column = width.count(separator)
    per_file = SECONDS_PER_MINUTE // WINDOW_PERIOD_S
    first = _file_index(files[0])
    for path in files:
        minute = _file_index(path) - first
        start = (minute + 1) * per_file
        if start < n_windows:
            value = np.nanmean(_read_columns(path, separator, [last_column]))
            temperature[start : start + per_file] = value
    return temperature
