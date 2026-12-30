"""Train on the learning bearings and evaluate once on the official test bearings."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
from numpy.typing import NDArray

from bearingsense.data.catalog import CUT_WINDOWS, OFFICIAL_RUL_S, life_windows
from bearingsense.evaluation.crossval import HeldOut, cross_validate
from bearingsense.evaluation.metrics import evaluate_life, warning_outcome
from bearingsense.evaluation.protocol import Fold, binomial_interval, bootstrap_interval
from bearingsense.evaluation.score import accuracy, percent_error
from bearingsense.experiments.selection import count_outcomes, vibration_g
from bearingsense.labels.alerts import AlertConfig, fixed_threshold_alert, life_alert
from bearingsense.labels.onset import OnsetConfig
from bearingsense.models.base import LifeModel, Run
from bearingsense.models.conformal import CalibrationSet, ConformalBand
from bearingsense.models.explain import Explainer
from bearingsense.models.zoo import BASELINES, LABELS, Blend, factory
from bearingsense.serving.predictor import Predictor

Array = NDArray[np.float64]

CURVE_LEVELS: Final = (0.5, 0.6, 0.7, 0.8, 0.9, 0.95)
IMPORTANCE_STRIDE: Final = 20


@dataclass(frozen=True, slots=True)
class Training:
    """The fitted product and the out-of-bearing predictions that calibrated it."""

    predictor: Predictor
    held_out: dict[str, HeldOut]

    @property
    def calibration(self) -> list[CalibrationSet]:
        """Errors on bearings the model had not seen."""
        return [item.calibration for item in self.held_out.values()]


def train(name: str, runs: Sequence[Run], level: float, device: str = "auto") -> Training:
    """Fit the selected model and calibrate its band on out-of-bearing errors."""
    held_out = cross_validate(factory(name, device), runs)
    model = factory(name, device)()
    model.fit(runs)
    band = ConformalBand(level).fit([item.calibration for item in held_out.values()])
    predictor = Predictor(model, band, Explainer(model), OnsetConfig(), AlertConfig())
    return Training(predictor, held_out)


def official_lives(runs: Sequence[Run]) -> list[Run]:
    """End each test recording at its official failure.

    The official cut-offs count from the first snapshot, so none may be missing.
    """
    for run in runs:
        if len(run.features) < life_windows(run.bearing_id):
            raise ValueError(f"{run.bearing_id}: snapshots are missing, the cut-off would shift")
    return [
        Run(run.bearing_id, run.features[: life_windows(run.bearing_id)], run.onset_config)
        for run in runs
    ]


@dataclass(frozen=True, slots=True)
class _Coverage:
    per_bearing: dict[str, float]
    at_cut: int


def _coverage(
    predictions: dict[str, Array], runs: Sequence[Run], calibration: Sequence[CalibrationSet],
    level: float,
) -> _Coverage:  # fmt: skip
    band = ConformalBand(level).fit(calibration)
    share, at_cut = {}, 0
    for run in runs:
        low, high = band.interval(predictions[run.bearing_id], run.wear_detected)
        inside = (run.target_s >= low) & (run.target_s <= high)
        share[run.bearing_id] = float(inside[:-1].mean())
        cut = CUT_WINDOWS[run.bearing_id] - 1
        at_cut += int(low[cut] <= OFFICIAL_RUL_S[run.bearing_id] <= high[cut])
    return _Coverage(share, at_cut)


def _official(model: LifeModel, runs: Sequence[Run]) -> dict[str, Any]:
    """Score a model at the official cut-offs, giving it the truncated recording only."""
    per_bearing = {}
    for run in runs:
        seen = run.until(CUT_WINDOWS[run.bearing_id])
        predicted = float(model.predict(seen)[-1])
        actual = OFFICIAL_RUL_S[run.bearing_id]
        per_bearing[run.bearing_id] = {
            "predicted_s": predicted,
            "error_percent": float(percent_error(actual, predicted)),
            "accuracy": float(accuracy(actual, predicted)),
        }
    scores = [item["accuracy"] for item in per_bearing.values()]
    low, high = bootstrap_interval(scores)
    errors = [abs(item["error_percent"]) for item in per_bearing.values()]
    return {
        "score": float(np.mean(scores)), "score_low": low, "score_high": high,
        "median_absolute_error_percent": float(np.median(errors)), "bearings": per_bearing,
    }  # fmt: skip


def importance(explainer: Explainer, runs: Sequence[Run]) -> list[dict[str, Any]]:
    """Mean share of each sign in the predictions, every bearing weighing the same."""
    shares = []
    for run in runs:
        rows = np.arange(0, len(run), IMPORTANCE_STRIDE)
        size = np.abs(explainer.contributions(run, rows)).mean(axis=0)
        shares.append(size / size.sum())
    mean = np.mean(shares, axis=0)
    order = np.argsort(-mean).tolist()
    return [{"sign": explainer.signs[i], "share": round(float(mean[i]), 4)} for i in order]


def evaluate_test(
    training: Training,
    others: dict[str, LifeModel],
    runs: Sequence[Run],
) -> dict[str, Any]:
    """Compute every number reported on the test bearings."""
    Fold(tuple(training.held_out), tuple(run.bearing_id for run in runs))
    predictor, calibration = training.predictor, training.calibration
    model, level = predictor.model, predictor.band.level
    official = {model.name: _official(model, runs)}
    official |= {name: _official(other, runs) for name, other in others.items()}
    predictions = {run.bearing_id: model.predict(run) for run in runs}
    main = _coverage(predictions, runs, calibration, level)
    rows, product, fixed, lead_s = [], [], [], {}
    for run in runs:
        name = run.bearing_id
        life, cut = predictions[name], CUT_WINDOWS[name] - 1
        low, high = predictor.band.interval(life, run.wear_detected)
        covered = bool(low[cut] <= OFFICIAL_RUL_S[name] <= high[cut])
        alert = life_alert(life, run.wear_detected, predictor.alert_config)
        limit = fixed_threshold_alert(vibration_g(run))
        product.append(warning_outcome(alert, len(run)))
        fixed.append(warning_outcome(limit, len(run)))
        lead_s[name] = None if alert is None else float(run.target_s[alert])
        rows.append({
            "bearing_id": name, "actual_s": OFFICIAL_RUL_S[name], "low_s": float(low[cut]),
            "high_s": float(high[cut]), "covered": covered,
            "life_s": float(run.target_s[0]), "onset": run.onset, "alert": alert,
            "warning": product[-1], "warning_fixed_limit": fixed[-1],
            "rmse_life_fraction": evaluate_life(name, run.target_s, life).rmse_life_fraction,
            **official[model.name]["bearings"][name],
        })  # fmt: skip
    shares = list(main.per_bearing.values())
    low_share, high_share = bootstrap_interval(shares)
    cut_low, cut_high = binomial_interval(main.at_cut, len(runs))
    curve = [
        {"nominal": nominal, "measured": float(np.mean(list(_coverage(
            predictions, runs, calibration, nominal).per_bearing.values())))}
        for nominal in CURVE_LEVELS
    ]  # fmt: skip
    return {
        "models": {
            name: {key: value for key, value in item.items() if key != "bearings"}
            | {"label": LABELS.get(name, name), "baseline": name in BASELINES}
            for name, item in official.items()
        },
        "bearings": rows,
        "rmse_life_fraction": float(np.mean([row["rmse_life_fraction"] for row in rows])),
        "coverage": {
            "nominal": level, "measured": float(np.mean(shares)), "low": low_share,
            "high": high_share, "per_bearing": main.per_bearing, "curve": curve,
            "at_cut": {"inside": main.at_cut, "total": len(runs), "low": cut_low, "high": cut_high},
        },
        "warnings": {"product": count_outcomes(product), "fixed_limit": count_outcomes(fixed)},
        "warning_lead_s": lead_s,
        "importance": importance(predictor.explainer, runs) if predictor.explainer else [],
    }  # fmt: skip


def fit_all(
    names: Sequence[str], runs: Sequence[Run], device: str = "auto"
) -> dict[str, LifeModel]:
    """Fit other candidates for the comparison table."""
    models = {}
    for name in names:
        model = factory(name, device)()
        model.fit(runs)
        if isinstance(model, Blend):
            model.name = name
        models[name] = model
    return models
