"""Named model factories, so that experiments and serving build the same models."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Final

import numpy as np
from numpy.typing import NDArray

from bearingsense.models.base import LifeModel, Run
from bearingsense.models.classical import (
    ExponentialWear,
    GradientBoosting,
    MeanLife,
    SimilarLives,
    SymmetricTrees,
)

Array = NDArray[np.float64]
Factory = Callable[[], LifeModel]


class Blend(LifeModel):
    """Geometric mean of several models."""

    def __init__(self, members: Sequence[LifeModel], name: str = "blend") -> None:
        """Keep the member models."""
        if not members:
            raise ValueError("A blend needs at least one member")
        self.members = list(members)
        self.name = name

    def fit(self, runs: Sequence[Run]) -> None:
        """Fit every member on the same bearings."""
        for member in self.members:
            member.fit(runs)

    def predict(self, run: Run) -> Array:
        """Average in log space, which matches relative errors."""
        result: Array = np.exp(
            np.mean([np.log(member.predict(run)) for member in self.members], axis=0)
        )
        return result


SEEDS: Final = (0, 1, 2)
NETWORKS: Final = ("gru", "tcn", "cnn")


def _boosting() -> LifeModel:
    return Blend([GradientBoosting({"seed": seed}) for seed in SEEDS], "lightgbm")


def _trees(name: str, targets: Sequence[bool]) -> Factory:
    def build() -> LifeModel:
        members = [SymmetricTrees(capped=capped, seed=seed) for capped in targets for seed in SEEDS]
        return Blend(members, name)

    return build


CLASSICAL: Final[dict[str, Factory]] = {
    "mean_life": MeanLife,
    "exponential_wear": ExponentialWear,
    "similar_lives": SimilarLives,
    "lightgbm": _boosting,
    "catboost": _trees("catboost", [False]),
    "catboost_capped": _trees("catboost_capped", [True]),
    "catboost_pair": _trees("catboost_pair", [False, True]),
}
BASELINES: Final = ("mean_life", "exponential_wear")
SELECTED: Final = "catboost_pair"
LABELS: Final[dict[str, str]] = {
    "mean_life": "Average life",
    "exponential_wear": "Exponential wear curve",
    "similar_lives": "Similar lives",
    "lightgbm": "LightGBM",
    "catboost": "CatBoost, plain target",
    "catboost_capped": "CatBoost, capped target",
    "catboost_pair": "CatBoost, both targets",
    "gru": "GRU",
    "tcn": "TCN",
    "cnn": "Spectrogram CNN",
}


def neural_factory(architecture: str, device: str = "auto") -> Factory:
    """Return a factory for a network, importing PyTorch only when it is needed."""

    def build() -> LifeModel:
        from bearingsense.models.neural import NetworkConfig, SequenceModel  # noqa: PLC0415

        members = [
            SequenceModel(NetworkConfig(architecture=architecture, seed=seed), device)  # type: ignore[arg-type]
            for seed in SEEDS
        ]
        return Blend(members, architecture)

    return build


def factory(name: str, device: str = "auto") -> Factory:
    """Look up a model by name."""
    if name in CLASSICAL:
        return CLASSICAL[name]
    if name in NETWORKS:
        return neural_factory(name, device)
    raise KeyError(f"Unknown model {name!r}")
