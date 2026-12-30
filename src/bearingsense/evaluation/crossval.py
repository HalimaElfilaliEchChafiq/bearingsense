"""Leave-one-bearing-out evaluation with calibration nested inside the folds."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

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
            CalibrationSet(run.bearing_id, run.target_s, predicted, run.since_onset > 0),
            evaluate_life(run.bearing_id, run.target_s, predicted),
        )
    return results


def held_out_coverage(held_out: dict[str, HeldOut], level: float) -> dict[str, float]:
    """Coverage on each bearing of a band calibrated on the other bearings."""
    sets = {name: item.calibration for name, item in held_out.items()}
    coverage = {}
    for fold in leave_one_out(list(sets)):
        band = ConformalBand(level).fit([sets[name] for name in fold.train])
        item = sets[fold.held_out[0]]
        low, high = band.interval(item.predicted_s, item.wear_detected)
        inside = (item.actual_s >= low) & (item.actual_s <= high)
        coverage[item.bearing_id] = float(inside[:-1].mean())
    return coverage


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
