"""Draw why impulses are kept: kurtosis over a life, with and without spike clipping."""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import numpy as np
from scipy.stats import kurtosis

from bearingsense.config import get_settings
from bearingsense.data.recording import Recording

mpl.use("Agg")
from matplotlib import pyplot as plt

BEARING = "Bearing1_1"
LIMIT = 5
SMOOTH = 12
OUTPUT = Path("docs/images/spike-clipping.png")
INK, MUTED, RULE, SHEET = "#18212A", "#5A626A", "#DCDDD6", "#FBFBF9"
KEPT, CLIPPED = "#0072A3", "#B4532A"


def clip(signal: np.ndarray) -> np.ndarray:
    """Replace samples beyond five median absolute deviations with the median."""
    centre = np.median(signal, axis=1, keepdims=True)
    distance = np.abs(signal - centre)
    spread = np.median(distance, axis=1, keepdims=True)
    return np.where(distance > LIMIT * spread, centre, signal)


def smooth(values: np.ndarray) -> np.ndarray:
    """Average over the trailing two minutes."""
    return np.convolve(values, np.ones(SMOOTH) / SMOOTH, mode="valid")


if __name__ == "__main__":
    signal = Recording.load(get_settings().recordings_dir / f"{BEARING}.parquet").horizontal
    kept = smooth(kurtosis(signal, axis=1, fisher=False))
    clipped = smooth(kurtosis(clip(signal), axis=1, fisher=False))
    hours = (np.arange(len(kept)) + SMOOTH) * 10 / 3600
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 11, "text.color": INK})
    figure, axis = plt.subplots(figsize=(9, 4), dpi=160, facecolor=SHEET)
    axis.set_facecolor(SHEET)
    axis.plot(hours, kept, color=KEPT, linewidth=1.8)
    axis.plot(hours, clipped, color=CLIPPED, linewidth=1.8)
    axis.set_xlim(0, hours[-1] * 1.2)
    axis.text(hours[-1] * 1.01, kept[-60:].mean(), "Impulses kept", color=INK, va="center")
    axis.text(hours[-1] * 1.01, clipped[-60:].mean(), "Impulses clipped", color=INK, va="center")
    axis.set_xlabel("Running time (hours)", color=MUTED)
    axis.set_ylabel("Kurtosis, 2 min average", color=MUTED)
    axis.tick_params(colors=MUTED, length=0)
    axis.grid(axis="y", color=RULE, linewidth=0.8)
    axis.spines[:].set_visible(False)
    figure.tight_layout()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(OUTPUT, facecolor=SHEET)
    share = np.mean(np.abs(signal - clip(signal)) > 0, axis=1)
    print(
        f"{BEARING}: kurtosis at the end {kept[-60:].mean():.1f} kept, "
        f"{clipped[-60:].mean():.1f} clipped; {100 * share[-60:].mean():.1f} % of samples altered "
        f"at the end, {100 * share[:60].mean():.2f} % at the start"
    )
