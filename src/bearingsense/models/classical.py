"""Baselines and models that need no neural network."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

import lightgbm as lgb
import numpy as np
from catboost import CatBoostRegressor, Pool
from numpy.typing import NDArray

from bearingsense.data.catalog import WINDOW_PERIOD_S
from bearingsense.features.trend import trailing_slope
from bearingsense.models.base import LifeModel, Run
from bearingsense.models.inputs import tabular

Array = NDArray[np.float64]

MIN_LIFE_S: Final = float(WINDOW_PERIOD_S)
MIN_GROWTH: Final = 1e-5


def log_target(run: Run, capped: bool = False) -> Array:
    """Log remaining life: errors become relative, as in the official score.

    ``capped`` gives the piecewise target: constant until wear is detected, then falling.
    """
    life = run.target_s
    if capped and run.onset is not None:
        life = np.minimum(life, life[run.onset])
    return np.log(np.maximum(life, MIN_LIFE_S))


def pooled_windows(runs: Sequence[Run], capped: bool = False) -> tuple[Array, Array, Array]:
    """Stack inputs, targets and weights; every bearing carries the same total weight."""
    return (
        np.concatenate([tabular(run)[0] for run in runs]),
        np.concatenate([log_target(run, capped) for run in runs]),
        np.concatenate([np.full(len(run), 1000 / len(run)) for run in runs]),
    )


class MeanLife(LifeModel):
    """Every bearing lives as long as the average training bearing."""

    name = "mean_life"

    def fit(self, runs: Sequence[Run]) -> None:
        """Store the mean life."""
        self.life_s = float(np.mean([len(run) for run in runs])) * WINDOW_PERIOD_S

    def predict(self, run: Run) -> Array:
        """Subtract the age from the mean life."""
        return np.maximum(self.life_s - run.features["elapsed_s"].to_numpy(), MIN_LIFE_S)


class ExponentialWear(LifeModel):
    """Classic wear curve: the log vibration level grows linearly up to a failure level.

    The failure level and the slowest credible growth come from the training bearings. The
    growth of the bearing itself is estimated over its recent past.
    """

    name = "exponential_wear"

    def __init__(self, windows: int = 60) -> None:
        """Set the length of the recent past used for the growth rate."""
        self.windows = windows

    def fit(self, runs: Sequence[Run]) -> None:
        """Learn the failure level and the longest life."""
        self.failure_level = float(np.median([run.indicator.max() for run in runs]))
        self.longest_s = float(max(len(run) for run in runs)) * WINDOW_PERIOD_S

    def predict(self, run: Run) -> Array:
        """Extrapolate the current growth to the failure level."""
        growth = np.maximum(trailing_slope(run.indicator, self.windows), MIN_GROWTH)
        remaining = (self.failure_level - run.indicator) / growth * WINDOW_PERIOD_S
        return np.clip(remaining, MIN_LIFE_S, self.longest_s)


class GradientBoosting(LifeModel):
    """LightGBM on trends, predicting log remaining life; each bearing weighs the same."""

    name = "lightgbm"

    def __init__(
        self, params: dict[str, float | int | str] | None = None, rounds: int = 300
    ) -> None:
        """Merge the given parameters over robust defaults."""
        self.params: dict[str, float | int | str] = {
            "objective": "l1",
            "learning_rate": 0.03,
            "num_leaves": 15,
            "min_data_in_leaf": 100,
            "feature_fraction": 0.5,
            "bagging_fraction": 0.7,
            "bagging_freq": 1,
            "lambda_l2": 5.0,
            "verbosity": -1,
            "seed": 0,
            "num_threads": 4,
            "deterministic": True,
        }
        self.params.update(params or {})
        self.rounds = rounds

    def fit(self, runs: Sequence[Run]) -> None:
        """Train on all windows of the training bearings."""
        self.feature_names = tabular(runs[0])[1]
        values, target, weight = pooled_windows(runs)
        data = lgb.Dataset(values, target, weight=weight, feature_name=self.feature_names)
        self.booster = lgb.train(self.params, data, self.rounds)

    def predict(self, run: Run) -> Array:
        """Predict each window independently."""
        values, _ = tabular(run)
        return np.exp(np.asarray(self.booster.predict(values), dtype=np.float64))

    def contributions(self, values: Array) -> Array:
        """Exact SHAP values per input, in log remaining life."""
        return np.asarray(self.booster.predict(values, pred_contrib=True))[:, :-1]


class SymmetricTrees(LifeModel):
    """CatBoost on trends, on the plain target or on the target capped at wear onset."""

    name = "catboost"

    def __init__(
        self,
        params: dict[str, float | int | str] | None = None,
        capped: bool = False,
        seed: int = 0,
    ) -> None:
        """Merge the given parameters over the values found by a bounded search."""
        self.params: dict[str, float | int | str] = {
            "iterations": 400,
            "learning_rate": 0.026,
            "depth": 3,
            "l2_leaf_reg": 3.1,
            "rsm": 0.83,
            "loss_function": "MAE",
            "thread_count": 4,
        }
        self.params.update(params or {})
        self.capped = capped
        self.seed = seed

    def fit(self, runs: Sequence[Run]) -> None:
        """Train on all windows of the training bearings."""
        self.feature_names = tabular(runs[0])[1]
        values, target, weight = pooled_windows(runs, self.capped)
        self.booster = CatBoostRegressor(
            random_seed=self.seed, verbose=0, allow_writing_files=False, **self.params
        )
        self.booster.fit(values, target, sample_weight=weight)

    def predict(self, run: Run) -> Array:
        """Predict each window independently."""
        values, _ = tabular(run)
        return np.exp(np.asarray(self.booster.predict(values), dtype=np.float64))

    def contributions(self, values: Array) -> Array:
        """Exact SHAP values per input, in log remaining life."""
        shap = self.booster.get_feature_importance(Pool(values), type="ShapValues")
        return np.asarray(shap, dtype=np.float64)[:, :-1]


class SimilarLives(LifeModel):
    """Match the recent wear curve with the training curves and vote on what was left."""

    name = "similar_lives"

    def __init__(self, windows: int = 60, neighbours: int = 40, stride: int = 3) -> None:
        """Set the matched length, the number of votes and the library stride."""
        self.windows, self.neighbours, self.stride = windows, neighbours, stride

    def _describe(self, run: Run) -> Array:
        level = run.indicator
        return np.stack(
            [
                level,
                np.maximum.accumulate(level),
                trailing_slope(level, self.windows) * self.windows,
                trailing_slope(level, self.windows * 3) * self.windows,
                0.3 * np.log1p(run.since_onset),
                0.2 * np.log1p(np.arange(len(run))),
            ],
            axis=1,
        )

    def fit(self, runs: Sequence[Run]) -> None:
        """Store a library of moments with their known remaining life."""
        described = [self._describe(run)[:: self.stride] for run in runs]
        self.library = np.concatenate(described)
        self.answers = np.concatenate([log_target(run)[:: self.stride] for run in runs])
        self.weights = np.concatenate([np.full(len(d), 1 / len(d)) for d in described])
        self.scale = self.library.std(axis=0) + 1e-6

    def predict(self, run: Run) -> Array:
        """Average the log remaining life of the closest moments."""
        queries = self._describe(run) / self.scale
        library = self.library / self.scale
        out = np.empty(len(queries))
        k = min(self.neighbours, len(library))
        for start in range(0, len(queries), 512):
            block = queries[start : start + 512]
            distance = ((block[:, None] - library[None]) ** 2).sum(axis=2)
            nearest = np.argpartition(distance, k - 1, axis=1)[:, :k]
            near = np.take_along_axis(distance, nearest, axis=1)
            weight = self.weights[nearest] / (near + 1e-3)
            out[start : start + 512] = (weight * self.answers[nearest]).sum(1) / weight.sum(1)
        return np.exp(out)
