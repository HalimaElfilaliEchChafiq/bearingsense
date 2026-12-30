"""Named model factories, so that experiments and serving build the same models."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Final

import numpy as np
from numpy.typing import NDArray

from bearingsense.models.base import LifeModel, Run
from bearingsense.models.classical import ExponentialWear, GradientBoosting, MeanLife, SimilarLives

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


CLASSICAL: Final[dict[str, Factory]] = {
    "mean_life": MeanLife,
    "exponential_wear": ExponentialWear,
    "similar_lives": SimilarLives,
    "lightgbm": GradientBoosting,
}


def neural_factory(architecture: str, device: str = "auto") -> Factory:
    """Return a factory for a network, importing PyTorch only when it is needed."""

    def build() -> LifeModel:
        from bearingsense.models.neural import NetworkConfig, SequenceModel  # noqa: PLC0415

        return SequenceModel(NetworkConfig(architecture=architecture), device)  # type: ignore[arg-type]

    return build


def factory(name: str, device: str = "auto") -> Factory:
    """Look up a model by name."""
    if name in CLASSICAL:
        return CLASSICAL[name]
    if name in {"gru", "tcn", "cnn"}:
        return neural_factory(name, device)
    raise KeyError(f"Unknown model {name!r}")
