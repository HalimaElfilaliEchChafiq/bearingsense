"""Leave-one-bearing-out comparison of every candidate on the six learning bearings."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Final

import numpy as np
from joblib import Parallel, delayed
from numpy.typing import NDArray

from bearingsense.evaluation.crossval import (
    HeldOut,
    coverage_of,
    cross_validate,
    nested_bands,
    summary,
)
from bearingsense.evaluation.metrics import warning_outcome
from bearingsense.evaluation.protocol import leave_one_out
from bearingsense.features.signal import EPS
from bearingsense.labels.alerts import AlertConfig, fixed_threshold_alert, life_alert
from bearingsense.models.base import LifeModel, Run
from bearingsense.models.zoo import CLASSICAL, NETWORKS, Blend, Factory, factory

Array = NDArray[np.float64]

CANDIDATES: Final = (*CLASSICAL, *NETWORKS)
DROPOUT_DRAWS: Final = 30
OUTCOMES: Final = ("useful", "early", "late", "missed")


def vibration_g(run: Run) -> Array:
    """Vibration level of both axes together."""
    level: Array = np.hypot(run.features["h_rms"].to_numpy(), run.features["v_rms"].to_numpy())
    return level


def count_outcomes(outcomes: Sequence[str]) -> dict[str, int]:
    """Count alerts by outcome, including the outcomes that never happened."""
    return {name: list(outcomes).count(name) for name in OUTCOMES}


def warnings_of(held_out: dict[str, HeldOut], runs: Sequence[Run]) -> dict[str, dict[str, int]]:
    """Compare the product's alert with a fixed vibration limit."""
    product, fixed = [], []
    for run in runs:
        predicted = held_out[run.bearing_id].calibration.predicted_s
        alert = life_alert(predicted, run.wear_detected, AlertConfig())
        product.append(warning_outcome(alert, len(run)))
        fixed.append(warning_outcome(fixed_threshold_alert(vibration_g(run)), len(run)))
    return {"product": count_outcomes(product), "fixed_limit": count_outcomes(fixed)}


def describe(
    build: Factory, held_out: dict[str, HeldOut], runs: Sequence[Run], level: float
) -> dict[str, Any]:
    """Summarise one candidate over the bearings left out."""
    coverage = coverage_of(nested_bands(build, runs, held_out, level), held_out)
    return {
        **summary(held_out),
        "scores": {key: item.metrics.score for key, item in held_out.items()},
        "coverage": coverage,
        "coverage_mean": float(np.mean(list(coverage.values()))),
        "warnings": warnings_of(held_out, runs),
    }


def _one(name: str, runs: Sequence[Run], level: float, device: str) -> tuple[str, dict[str, Any]]:
    build = factory(name, device)
    return name, describe(build, cross_validate(build, runs), runs, level)


def compare(
    names: Sequence[str], runs: Sequence[Run], level: float, jobs: int, device: str = "auto"
) -> dict[str, dict[str, Any]]:
    """Evaluate every candidate with the same folds."""
    results = Parallel(n_jobs=jobs)(delayed(_one)(name, runs, level, device) for name in names)
    return dict(results)


def _draws(model: LifeModel, run: Run, draws: int) -> Array:
    if isinstance(model, Blend):
        return np.concatenate([_draws(member, run, draws) for member in model.members])
    from bearingsense.models.neural import SequenceModel  # noqa: PLC0415 - optional PyTorch

    if not isinstance(model, SequenceModel):
        raise TypeError(f"{model.name} has no dropout to sample")
    return model.sample(run, draws)


def _log_width(low: Array, high: Array) -> float:
    return float(np.median(np.log((high + EPS) / (low + EPS))))


def interval_comparison(
    name: str, runs: Sequence[Run], level: float, device: str = "auto"
) -> dict[str, dict[str, float]]:
    """Coverage and width of Monte-Carlo dropout and of conformal bands for one network.

    The width is the median log ratio between the upper and the lower end.
    """
    build = factory(name, device)
    by_name = {run.bearing_id: run for run in runs}
    tail = (1 - level) / 2
    covered, widths = [], []
    for fold in leave_one_out(list(by_name)):
        model = build()
        model.fit([by_name[key] for key in fold.train])
        run = by_name[fold.held_out[0]]
        low, high = np.quantile(_draws(model, run, DROPOUT_DRAWS), [tail, 1 - tail], axis=0)
        inside = (run.target_s >= low) & (run.target_s <= high)
        covered.append(float(inside[:-1].mean()))
        widths.append(_log_width(low, high))
    held_out = cross_validate(build, runs)
    bands = nested_bands(build, runs, held_out, level)
    spread = [_log_width(low, high) for low, high in bands.values()]
    return {
        "mc_dropout": {
            "coverage": float(np.mean(covered)),
            "median_log_width": float(np.mean(widths)),
        },
        "conformal": {
            "coverage": float(np.mean(list(coverage_of(bands, held_out).values()))),
            "median_log_width": float(np.mean(spread)),
        },
    }
