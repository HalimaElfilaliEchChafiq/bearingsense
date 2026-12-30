"""Leave-one-bearing-out folds and intervals that count bearings, not windows."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.stats import beta

Array = NDArray[np.float64]


class LeakageError(RuntimeError):
    """A bearing appears on both sides of a split."""


@dataclass(frozen=True, slots=True)
class Fold:
    """One split at the level of whole bearings."""

    train: tuple[str, ...]
    held_out: tuple[str, ...]

    def __post_init__(self) -> None:
        """Refuse a fold that shares a bearing."""
        shared = set(self.train) & set(self.held_out)
        if shared:
            raise LeakageError(f"Bearings used for training and testing: {sorted(shared)}")


def leave_one_out(bearings: Sequence[str]) -> Iterator[Fold]:
    """Yield one fold per bearing."""
    if len(set(bearings)) != len(bearings):
        raise LeakageError("Bearing identifiers must be unique")
    for held_out in bearings:
        yield Fold(tuple(b for b in bearings if b != held_out), (held_out,))


def binomial_interval(successes: int, trials: int, level: float = 0.95) -> tuple[float, float]:
    """Exact Clopper-Pearson interval for a proportion."""
    if not 0 <= successes <= trials or trials == 0:
        raise ValueError("Need 0 <= successes <= trials and at least one trial")
    tail = (1 - level) / 2
    low = float(beta.ppf(tail, successes, trials - successes + 1)) if successes else 0.0
    high = (
        float(beta.ppf(1 - tail, successes + 1, trials - successes)) if successes < trials else 1.0
    )
    return low, high


def bootstrap_interval(
    per_bearing: Sequence[float],
    statistic: Callable[[Array], float] = lambda values: float(np.mean(values)),
    level: float = 0.95,
    draws: int = 10_000,
    seed: int = 0,
) -> tuple[float, float]:
    """Percentile interval obtained by resampling bearings."""
    values = np.asarray(per_bearing, dtype=np.float64)
    if values.size == 0:
        raise ValueError("Need at least one bearing")
    rng = np.random.default_rng(seed)
    samples = values[rng.integers(0, values.size, (draws, values.size))]
    results = np.apply_along_axis(statistic, 1, samples)
    tail = (1 - level) / 2
    low, high = np.quantile(results, [tail, 1 - tail])
    return float(low), float(high)
