"""In-memory recording of one bearing and its Parquet representation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from numpy.typing import NDArray

from bearingsense.data.catalog import WINDOW_PERIOD_S

Floats = NDArray[np.float32]
ROW_GROUP_WINDOWS = 256


class RecordingError(ValueError):
    """A recording is missing or malformed."""


@dataclass(frozen=True, slots=True)
class Recording:
    """Vibration snapshots of one bearing, one row per snapshot.

    ``horizontal`` and ``vertical`` have shape ``(windows, samples)`` in g.
    ``temperature`` is in degrees Celsius, NaN where the rig did not record it.
    """

    bearing_id: str
    horizontal: Floats
    vertical: Floats
    temperature: Floats

    def __post_init__(self) -> None:
        """Validate shapes once, at the boundary."""
        if self.horizontal.ndim != 2 or self.horizontal.shape != self.vertical.shape:  # noqa: PLR2004 - two axes
            raise RecordingError(
                f"{self.bearing_id}: both axes need the same (windows, samples) shape, "
                f"got {self.horizontal.shape} and {self.vertical.shape}"
            )
        if self.temperature.shape != (self.n_windows,):
            raise RecordingError(f"{self.bearing_id}: one temperature per window is required")

    @property
    def n_windows(self) -> int:
        """Number of snapshots."""
        return int(self.horizontal.shape[0])

    @property
    def elapsed_s(self) -> NDArray[np.float64]:
        """Seconds since the first snapshot."""
        return np.arange(self.n_windows, dtype=np.float64) * WINDOW_PERIOD_S

    def until(self, n_windows: int) -> Recording:
        """Return the recording as it was known after ``n_windows`` snapshots."""
        return Recording(
            self.bearing_id,
            self.horizontal[:n_windows],
            self.vertical[:n_windows],
            self.temperature[:n_windows],
        )

    def save(self, path: Path) -> None:
        """Write the recording to Parquet."""
        path.parent.mkdir(parents=True, exist_ok=True)
        samples = self.horizontal.shape[1]
        table = pa.table(
            {
                "horizontal": pa.FixedSizeListArray.from_arrays(self.horizontal.ravel(), samples),
                "vertical": pa.FixedSizeListArray.from_arrays(self.vertical.ravel(), samples),
                "temperature": pa.array(self.temperature),
            },
            metadata={"bearing_id": self.bearing_id},
        )
        pq.write_table(
            table,
            path,
            compression="zstd",
            row_group_size=ROW_GROUP_WINDOWS,
            use_dictionary=False,
            column_encoding={
                "horizontal.list.element": "BYTE_STREAM_SPLIT",
                "vertical.list.element": "BYTE_STREAM_SPLIT",
            },
        )

    @classmethod
    def load(cls, path: Path) -> Recording:
        """Read a recording written by :meth:`save`."""
        if not path.exists():
            raise RecordingError(
                f"Data not found at {path}. Run `bearingsense data prepare` or "
                "`docker compose run --rm data` first."
            )
        table = pq.read_table(path)
        names = {"horizontal", "vertical", "temperature"}
        if not names <= set(table.column_names):
            raise RecordingError(f"{path} is not a recording: expected columns {sorted(names)}")
        bearing_id = (table.schema.metadata or {}).get(b"bearing_id", b"unknown").decode()

        def matrix(name: str) -> Floats:
            column = table[name].combine_chunks()
            values: Floats = column.flatten().to_numpy(zero_copy_only=False)
            return values.reshape(table.num_rows, -1).astype(np.float32, copy=False)

        return cls(
            bearing_id,
            matrix("horizontal"),
            matrix("vertical"),
            table["temperature"].to_numpy().astype(np.float32),
        )
