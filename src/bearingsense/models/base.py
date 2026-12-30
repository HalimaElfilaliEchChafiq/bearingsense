"""Common types: a run is one bearing seen through its features."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import cached_property

import numpy as np
import polars as pl
from numpy.typing import NDArray

from bearingsense.data.catalog import Condition, condition_of
from bearingsense.labels.onset import OnsetConfig, detect_onset, health_indicator
from bearingsense.labels.targets import remaining_life_s

Array = NDArray[np.float64]


@dataclass(frozen=True)
class Run:
    """Features of one bearing up to some moment.

    ``complete`` is true only when the run ends at failure; targets exist only then.
    """

    bearing_id: str
    features: pl.DataFrame
    onset_config: OnsetConfig = field(default_factory=OnsetConfig)
    complete: bool = True

    def __len__(self) -> int:
        """Return the number of windows seen."""
        return self.features.height

    @property
    def condition(self) -> Condition:
        """Operating condition."""
        return condition_of(self.bearing_id)

    @cached_property
    def indicator(self) -> Array:
        """Health indicator at each window."""
        return health_indicator(self.features, self.onset_config)

    @cached_property
    def onset(self) -> int | None:
        """Window at which wear was declared."""
        return detect_onset(self.indicator, self.onset_config)

    @cached_property
    def since_onset(self) -> Array:
        """Windows since wear was declared, zero before."""
        index = np.arange(len(self), dtype=np.float64)
        return np.zeros(len(self)) if self.onset is None else np.maximum(index - self.onset, 0.0)

    @cached_property
    def wear_detected(self) -> NDArray[np.bool_]:
        """Whether wear had been declared at each window."""
        return np.arange(len(self)) >= (len(self) if self.onset is None else self.onset)

    @property
    def target_s(self) -> Array:
        """True remaining life in seconds."""
        if not self.complete:
            raise ValueError(f"{self.bearing_id} has not failed yet: its remaining life is unknown")
        return remaining_life_s(len(self))

    def until(self, windows: int) -> Run:
        """Return the run as it was known after ``windows`` windows."""
        return Run(self.bearing_id, self.features[:windows], self.onset_config, complete=False)


class LifeModel(ABC):
    """Predicts remaining life in seconds at every window of a run.

    The prediction at window ``t`` may use windows up to ``t`` only.
    """

    name: str

    @abstractmethod
    def fit(self, runs: Sequence[Run]) -> None:
        """Learn from complete runs."""

    @abstractmethod
    def predict(self, run: Run) -> Array:
        """Return the remaining life in seconds at each window."""
