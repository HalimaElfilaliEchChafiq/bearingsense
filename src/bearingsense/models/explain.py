"""Which signs weighed most in a prediction, in words a technician knows."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

import numpy as np
from numpy.typing import NDArray

from bearingsense.models.base import Run
from bearingsense.models.classical import GradientBoosting
from bearingsense.models.inputs import tabular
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


class Explainer:
    """Exact tree SHAP values of the boosting model, summed by sign."""

    def __init__(self, model: GradientBoosting) -> None:
        """Keep the fitted boosting model."""
        self.model = model
        signs = [sign_of(name) for name in model.feature_names]
        self.signs = sorted(set(signs))
        self._groups = np.array([self.signs.index(sign) for sign in signs])

    def contributions(self, run: Run, rows: NDArray[np.int64]) -> Array:
        """Return ``(rows, signs)`` contributions in log remaining life."""
        values = tabular(run)[0][rows]
        raw = np.asarray(self.model.booster.predict(values, pred_contrib=True))[:, :-1]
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
