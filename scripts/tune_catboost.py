"""Search the CatBoost settings on the six learning bearings, one left out at a time.

The search and the reported learning score use the same six bearings, so that score is
optimistic. The test bearings are never read here.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Final

import numpy as np
import optuna

from bearingsense.config import get_settings
from bearingsense.data.catalog import LEARNING_BEARINGS
from bearingsense.evaluation.crossval import cross_validate, summary
from bearingsense.features.store import load_features
from bearingsense.models.base import Run
from bearingsense.models.classical import SymmetricTrees
from bearingsense.models.zoo import Blend

CHECK_SEEDS: Final = (11, 12, 13, 14)
# The first trial: common values, chosen by hand before the search.
START: Final = {
    "iterations": 400, "learning_rate": 0.04, "depth": 5, "l2_leaf_reg": 8.0, "rsm": 1.0,
    "loss_function": "MAE",
}  # fmt: skip


def score(runs: list[Run], params: dict[str, Any], seeds: tuple[int, ...]) -> float:
    """Mean official score over the bearings left out."""

    def build() -> Blend:
        members = [SymmetricTrees(params, capped=c, seed=s) for c in (False, True) for s in seeds]
        return Blend(members, "search")

    return summary(cross_validate(build, runs))["score_mean"]


def suggest(trial: optuna.Trial) -> dict[str, Any]:
    """Draw one combination of settings."""
    return {
        "iterations": trial.suggest_int("iterations", 150, 600, step=50),
        "learning_rate": trial.suggest_float("learning_rate", 0.02, 0.1, log=True),
        "depth": trial.suggest_int("depth", 3, 6),
        "l2_leaf_reg": trial.suggest_float("l2_leaf_reg", 1, 30, log=True),
        "rsm": trial.suggest_float("rsm", 0.2, 1),
        "loss_function": trial.suggest_categorical("loss_function", ["MAE", "RMSE"]),
    }


def main() -> None:
    """Run the search and check the winner on seeds the search did not use."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=30)
    parser.add_argument("--output", type=Path, default=Path("artifacts/tuning.json"))
    options = parser.parse_args()
    frames = load_features(get_settings().features_dir, LEARNING_BEARINGS)
    runs = [Run(name, frame) for name, frame in frames.items()]
    study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=0))
    study.enqueue_trial(dict(START))
    study.optimize(lambda trial: score(runs, suggest(trial), (0,)), n_trials=options.trials)
    result = {
        "trials": len(study.trials),
        "best": study.best_params,
        "search_score": study.best_value,
        "median_trial_score": float(
            np.median([t.value for t in study.trials if t.value is not None])
        ),
        "score_on_other_seeds": score(runs, study.best_params, CHECK_SEEDS),
    }
    options.output.parent.mkdir(parents=True, exist_ok=True)
    options.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
