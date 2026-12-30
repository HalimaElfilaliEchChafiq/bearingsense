"""Leave-one-bearing-out evaluation with calibration nested inside the folds."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations

import numpy as np
from numpy.typing import NDArray

from bearingsense.evaluation.metrics import BearingMetrics, evaluate_life
from bearingsense.evaluation.protocol import leave_one_out
from bearingsense.models.base import Run
from bearingsense.models.conformal import CalibrationSet, ConformalBand
from bearingsense.models.zoo import Factory

Array = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class HeldOut:
    """Prediction of a model on a bearing it never saw."""

    calibration: CalibrationSet
    metrics: BearingMetrics


def cross_validate(factory: Factory, runs: Sequence[Run]) -> dict[str, HeldOut]:
    """Train once per bearing and predict the bearing left out."""
    by_name = {run.bearing_id: run for run in runs}
    results = {}
    for fold in leave_one_out(list(by_name)):
        model = factory()
        model.fit([by_name[name] for name in fold.train])
        run = by_name[fold.held_out[0]]
        predicted = model.predict(run)
        results[run.bearing_id] = HeldOut(
            CalibrationSet(run.bearing_id, run.target_s, predicted, run.wear_detected),
            evaluate_life(run.bearing_id, run.target_s, predicted),
        )
    return results


def nested_bands(
    factory: Factory, runs: Sequence[Run], held_out: dict[str, HeldOut], level: float
) -> dict[str, tuple[Array, Array]]:
    """Band of each bearing, calibrated without that bearing at any step.

    The errors that calibrate the band of one bearing come from models trained without it,
    so each pair of bearings needs its own model.
    """
    errors: dict[str, list[CalibrationSet]] = {run.bearing_id: [] for run in runs}
    for first, second in combinations(runs, 2):
        model = factory()
        model.fit(
            [run for run in runs if run.bearing_id not in (first.bearing_id, second.bearing_id)]
        )
        for tested, other in ((first, second), (second, first)):
            errors[tested.bearing_id].append(
                CalibrationSet(
                    other.bearing_id, other.target_s, model.predict(other), other.wear_detected
                )
            )
    bands = {}
    for name, sets in errors.items():
        item = held_out[name].calibration
        band = ConformalBand(level).fit(sets)
        bands[name] = band.interval(item.predicted_s, item.wear_detected)
    return bands


def coverage_of(
    bands: dict[str, tuple[Array, Array]], held_out: dict[str, HeldOut]
) -> dict[str, float]:
    """Share of each life spent inside its band."""
    share = {}
    for name, (low, high) in bands.items():
        actual = held_out[name].calibration.actual_s
        share[name] = float(((actual >= low) & (actual <= high))[:-1].mean())
    return share


def summary(held_out: dict[str, HeldOut]) -> dict[str, float]:
    """Mean and spread over bearings."""
    metrics = [item.metrics for item in held_out.values()]
    score = np.array([m.score for m in metrics])
    rmse = np.array([m.rmse_life_fraction for m in metrics])
    log_error = np.array([m.median_absolute_log_error for m in metrics])
    return {
        "score_mean": float(score.mean()),
        "score_std": float(score.std(ddof=1)),
        "rmse_mean": float(rmse.mean()),
        "rmse_std": float(rmse.std(ddof=1)),
        "log_error_mean": float(log_error.mean()),
    }
