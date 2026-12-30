"""Synthetic run-to-failure recordings, so that everything runs without the real dataset."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from bearingsense.data.catalog import GEOMETRY, SAMPLE_RATE_HZ, WINDOW_SAMPLES, condition_of
from bearingsense.data.recording import Recording

RESONANCE_HZ = 3_800.0
RESONANCE_DECAY_S = 0.0012
AMBIENT_C = 35.0
WARMING_C = 45.0


@dataclass(frozen=True, slots=True)
class SyntheticSpec:
    """Parameters of one generated life."""

    bearing_id: str
    n_windows: int = 240
    onset_fraction: float = 0.6
    noise_g: float = 0.4
    final_impulse_g: float = 18.0
    seed: int = 0


def generate(spec: SyntheticSpec) -> Recording:
    """Generate healthy noise plus repeated impacts that grow after the onset of wear.

    Impacts repeat at the theoretical outer-race frequency and ring at a structural
    resonance, which is the textbook model of a localised defect.
    """
    if not 0 < spec.onset_fraction < 1:
        raise ValueError("onset_fraction must be between 0 and 1")
    rng = np.random.default_rng(spec.seed)
    shaft_hz = condition_of(spec.bearing_id).shaft_hz
    defect_hz = GEOMETRY.characteristic_frequencies(shaft_hz)["bpfo"]
    time = np.arange(WINDOW_SAMPLES) / SAMPLE_RATE_HZ
    life = np.linspace(0, 1, spec.n_windows)
    severity = np.clip((life - spec.onset_fraction) / (1 - spec.onset_fraction), 0, 1) ** 2

    phase = rng.uniform(0, 1 / defect_hz, spec.n_windows)[:, None]
    since_impact = np.mod(time[None, :] + phase, 1 / defect_hz)
    ringing = np.exp(-since_impact / RESONANCE_DECAY_S) * np.sin(
        2 * np.pi * RESONANCE_HZ * since_impact
    )
    shaft = 0.15 * np.sin(2 * np.pi * shaft_hz * time)[None, :]
    axes = []
    for gain in (1.0, 0.7):
        noise = rng.normal(0, spec.noise_g, (spec.n_windows, WINDOW_SAMPLES))
        wear = severity[:, None] * spec.final_impulse_g * gain * ringing
        axes.append((noise * (1 + severity[:, None]) + shaft + wear).astype(np.float32))
    temperature = AMBIENT_C + WARMING_C * severity + rng.normal(0, 0.3, spec.n_windows)
    return Recording(spec.bearing_id, axes[0], axes[1], temperature.astype(np.float32))


def generate_fleet(seed: int = 0, n_windows: int = 240) -> dict[str, Recording]:
    """Generate a small fleet with varied lives, two or more bearings per condition."""
    rng = np.random.default_rng(seed)
    identifiers = [f"Bearing{condition}_{index}" for condition in (1, 2, 3) for index in (1, 2, 3)]
    fleet = {}
    for number, bearing_id in enumerate(identifiers):
        spec = SyntheticSpec(
            bearing_id,
            n_windows=int(n_windows * rng.uniform(0.6, 1.4)),
            onset_fraction=float(rng.uniform(0.45, 0.8)),
            seed=seed + number,
        )
        fleet[bearing_id] = generate(spec)
    return fleet
