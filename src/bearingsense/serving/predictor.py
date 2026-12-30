"""Turn a recording into a timeline with the installed model."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
from numpy.typing import NDArray

from bearingsense.data.recording import Recording
from bearingsense.features.signal import extract
from bearingsense.features.spectrogram import log_spectrogram
from bearingsense.labels.alerts import AlertConfig, life_alert
from bearingsense.labels.onset import OnsetConfig, threshold
from bearingsense.labels.targets import Stage
from bearingsense.models.artifacts import load_bundle, save_bundle
from bearingsense.models.base import LifeModel, Run
from bearingsense.models.classical import MeanLife
from bearingsense.models.conformal import ConformalBand
from bearingsense.models.explain import DRIVER_STRIDE, Explainer
from bearingsense.serving.timeline import Timeline

Array = NDArray[np.float64]

DECIMALS: Final = 4


@dataclass
class Predictor:
    """A fitted model with its band, detector and alert rule."""

    model: LifeModel
    band: ConformalBand
    explainer: Explainer | None
    onset_config: OnsetConfig
    alert_config: AlertConfig

    @classmethod
    def features_only(cls) -> Predictor:
        """Return a predictor that computes features before any model exists."""
        return cls(MeanLife(), ConformalBand(), None, OnsetConfig(), AlertConfig())

    @property
    def name(self) -> str:
        """Name of the installed model."""
        return self.model.name

    def save(self, folder: Path) -> None:
        """Write the bundle."""
        save_bundle(folder, self.model, self.band, self.onset_config, self.alert_config)

    @classmethod
    def load(cls, folder: Path) -> Predictor:
        """Read a bundle after checking its digest."""
        return cls(*load_bundle(folder))

    def run_of(self, recording: Recording, complete: bool = False) -> Run:
        """Compute the features of a recording."""
        bands = log_spectrogram(recording).reshape(recording.n_windows, -1)
        features = extract(recording).with_columns(
            **{f"band_{index:03d}": bands[:, index] for index in range(bands.shape[1])}
        )
        return Run(recording.bearing_id, features, self.onset_config, complete=complete)

    def timeline(
        self, recording: Recording, complete: bool = False, last_only: bool = False
    ) -> Timeline:
        """Predict at every window; ``last_only`` explains only the last one."""
        return self.timeline_of(self.run_of(recording, complete), last_only)

    def timeline_of(self, run: Run, last_only: bool = False) -> Timeline:
        """Build the timeline of a run whose features are already known."""
        life = self.model.predict(run)
        worn = run.wear_detected
        low, high = self.band.interval(life, worn)
        alert = life_alert(life, worn, self.alert_config)
        stages: list[Stage] = [
            "healthy" if not is_worn else "critical" if late else "degrading"
            for is_worn, late in zip(
                worn, np.arange(len(run)) >= (len(run) if alert is None else alert), strict=True
            )
        ]
        rows = np.array([len(run) - 1]) if last_only else np.arange(0, len(run), DRIVER_STRIDE)
        condition = run.condition
        energy = np.hypot(run.features["h_rms"].to_numpy(), run.features["v_rms"].to_numpy())

        def rounded(values: Array, decimals: int = DECIMALS) -> list[float]:
            return [float(v) for v in np.round(values, decimals)]

        return Timeline(
            bearing_id=run.bearing_id,
            condition_id=condition.id,
            speed_rpm=condition.speed_rpm,
            load_n=condition.load_n,
            level_ratio=rounded(np.exp(run.indicator), 3),
            indicator=rounded(run.indicator),
            threshold=rounded(threshold(run.indicator, self.onset_config)),
            kurtosis=rounded(run.features["h_kurtosis"].to_numpy(), 2),
            rms_g=rounded(energy, 3),
            life_s=rounded(life, 0),
            low_s=rounded(low, 0),
            high_s=rounded(high, 0),
            stage=stages,
            drivers=[] if self.explainer is None else self.explainer.drivers(run, rows),
            driver_stride=DRIVER_STRIDE,
            onset=run.onset,
            alert=alert,
            actual_s=rounded(run.target_s, 0) if run.complete else None,
        )
