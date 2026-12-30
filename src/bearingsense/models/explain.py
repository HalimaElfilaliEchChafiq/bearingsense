"""Which signs weighed most in a prediction, in words a technician knows."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

import numpy as np
from numpy.typing import NDArray

from bearingsense.models.base import LifeModel, Run
from bearingsense.models.classical import GradientBoosting, SymmetricTrees
from bearingsense.models.inputs import tabular
from bearingsense.models.zoo import Blend
from bearingsense.serving.timeline import Driver

Array = NDArray[np.float64]

DRIVER_STRIDE: Final = 5
TOP: Final = 3
RULES: Final = (
    ("slope", "Speed of change"),
    ("rms", "Vibration level"),
    ("peak", "Vibration level"),
    ("indicator", "Vibration level"),
    ("envelope", "Repeating shocks"),
    ("kurtosis", "Impulses"),
    ("crest", "Impulses"),
    ("wavelet", "Frequency content"),
    ("centroid", "Frequency content"),
    ("entropy", "Frequency content"),
    ("since_onset", "Time since wear began"),
    ("wear_detected", "Time since wear began"),
    ("age", "Running time"),
)


def sign_of(feature: str) -> str:
    """Name the sign behind a model input."""
    for fragment, sign in RULES:
        if fragment in feature:
            return sign
    return "Speed and load"


Trees = GradientBoosting | SymmetricTrees


def tree_members(model: LifeModel) -> list[Trees]:
    """List the fitted tree models inside a model."""
    if isinstance(model, Blend):
        return [tree for member in model.members for tree in tree_members(member)]
    return [model] if isinstance(model, GradientBoosting | SymmetricTrees) else []


class Explainer:
    """Exact tree SHAP values, averaged over the trees of a blend and summed by sign.

    A blend averages its members in log space, so the mean of their SHAP values is the SHAP
    value of the blend itself when every member is a tree model.
    """

    def __init__(self, model: LifeModel) -> None:
        """Keep the fitted tree models."""
        self.trees = tree_members(model)
        if not self.trees:
            raise ValueError(f"{model.name} has no tree model to explain")
        signs = [sign_of(name) for name in self.trees[0].feature_names]
        self.signs = sorted(set(signs))
        self._groups = np.array([self.signs.index(sign) for sign in signs])

    def contributions(self, run: Run, rows: NDArray[np.int64]) -> Array:
        """Return ``(rows, signs)`` contributions in log remaining life."""
        values = tabular(run)[0][rows]
        raw = np.mean([tree.contributions(values) for tree in self.trees], axis=0)
        out = np.zeros((len(rows), len(self.signs)))
        for column in range(raw.shape[1]):
            out[:, self._groups[column]] += raw[:, column]
        return out

    def drivers(self, run: Run, rows: NDArray[np.int64]) -> list[list[Driver]]:
        """Return the strongest signs at each requested window."""
        result = []
        for row in self.contributions(run, rows):
            total = np.abs(row).sum() + 1e-12
            order: Sequence[int] = np.argsort(-np.abs(row))[:TOP].tolist()
            result.append(
                [
                    Driver(
                        sign=self.signs[i],
                        direction="longer" if row[i] > 0 else "shorter",
                        share=round(float(abs(row[i]) / total), 3),
                    )
                    for i in order
                ]
            )
        return result
