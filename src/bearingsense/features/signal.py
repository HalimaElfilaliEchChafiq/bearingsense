"""Per-window signal features, computed for all windows of a bearing at once."""

from __future__ import annotations

from typing import Final

import numpy as np
import polars as pl
import pywt
from numpy.typing import NDArray
from scipy import fft as sfft

from bearingsense.data.catalog import GEOMETRY, SAMPLE_RATE_HZ, condition_of
from bearingsense.data.recording import Floats, Recording

Array = NDArray[np.float64]

EPS: Final = 1e-12
BATCH_WINDOWS: Final = 256
ENVELOPE_BAND_HZ: Final = (2_000.0, 10_000.0)
HARMONICS: Final = (1, 2, 3)
ENVELOPE_LINES: Final = ("bpfo", "bpfi", "bsf")
WAVELET: Final = "db4"
WAVELET_LEVEL: Final = 3


def time_features(x: Array) -> dict[str, Array]:
    """Shape and energy statistics of each row."""
    centred = x - x.mean(axis=1, keepdims=True)
    squared = centred**2
    variance = squared.mean(axis=1)
    std = np.sqrt(variance)
    absolute = np.abs(centred)
    peak = absolute.max(axis=1)
    mean_abs = absolute.mean(axis=1)
    return {
        "rms": std,
        "peak": peak,
        "peak_to_peak": np.ptp(x, axis=1),
        "kurtosis": (squared**2).mean(axis=1) / (variance**2 + EPS) - 3.0,
        "skewness": (squared * centred).mean(axis=1) / (variance * std + EPS),
        "crest": peak / (std + EPS),
        "impulse": peak / (mean_abs + EPS),
        "shape": std / (mean_abs + EPS),
    }


def power_spectrum(x: Array) -> tuple[Array, Array]:
    """Return frequencies and the Hann-windowed one-sided power of each row."""
    n = x.shape[1]
    window = np.hanning(n)
    spectrum = sfft.rfft((x - x.mean(axis=1, keepdims=True)) * window, axis=1)
    power = np.abs(spectrum) ** 2 * 2 / np.sum(window) ** 2
    return sfft.rfftfreq(n, 1 / SAMPLE_RATE_HZ), power


def envelope_spectrum(x: Array) -> tuple[Array, Array]:
    """Return the amplitude spectrum of the band-passed Hilbert envelope of each row."""
    n = x.shape[1]
    frequencies = sfft.fftfreq(n, 1 / SAMPLE_RATE_HZ)
    keep = (frequencies >= ENVELOPE_BAND_HZ[0]) & (frequencies <= ENVELOPE_BAND_HZ[1])
    analytic = sfft.ifft(sfft.fft(x, axis=1) * (2.0 * keep), axis=1)
    envelope = np.abs(analytic)
    envelope -= envelope.mean(axis=1, keepdims=True)
    amplitude = np.abs(sfft.rfft(envelope, axis=1)) * 2 / n
    return sfft.rfftfreq(n, 1 / SAMPLE_RATE_HZ), amplitude


def line_amplitude(frequencies: Array, spectrum: Array, target_hz: float) -> Array:
    """Largest amplitude within one bin of a theoretical frequency."""
    centre = int(np.argmin(np.abs(frequencies - target_hz)))
    result: Array = spectrum[:, max(centre - 1, 0) : centre + 2].max(axis=1)
    return result


def spectral_features(frequencies: Array, power: Array) -> dict[str, Array]:
    """Location, spread and disorder of the spectrum."""
    total = power.sum(axis=1) + EPS
    share = power / total[:, None]
    centroid = share @ frequencies
    entropy = -(share * np.log(share + EPS)).sum(axis=1) / np.log(power.shape[1])
    amplitude = np.sqrt(power)
    centred = amplitude - amplitude.mean(axis=1, keepdims=True)
    variance = (centred**2).mean(axis=1)
    return {
        "centroid_hz": centroid,
        "spectral_entropy": entropy,
        "spectral_kurtosis": (centred**4).mean(axis=1) / (variance**2 + EPS) - 3.0,
    }


def wavelet_features(x: Array) -> dict[str, Array]:
    """Log energy of each wavelet-packet band, ordered by frequency."""
    packet = pywt.WaveletPacket(x, WAVELET, mode="periodization", maxlevel=WAVELET_LEVEL, axis=1)
    nodes = packet.get_level(WAVELET_LEVEL, order="freq")
    return {
        f"wavelet_{band}": np.log((node.data**2).mean(axis=1) + EPS)
        for band, node in enumerate(nodes)
    }


def _axis_features(signal: Floats, shaft_hz: float) -> dict[str, Array]:
    x = signal.astype(np.float64)
    lines = GEOMETRY.characteristic_frequencies(shaft_hz)
    frequencies, power = power_spectrum(x)
    envelope_frequencies, envelope = envelope_spectrum(x)
    out = time_features(x) | spectral_features(frequencies, power) | wavelet_features(x)
    amplitude = np.sqrt(power)
    for name, line_hz in lines.items():
        out[f"line_{name}"] = line_amplitude(frequencies, amplitude, line_hz)
    for name in ENVELOPE_LINES:
        for harmonic in HARMONICS:
            out[f"envelope_{name}_{harmonic}"] = line_amplitude(
                envelope_frequencies, envelope, harmonic * lines[name]
            )
    return out


def extract(recording: Recording) -> pl.DataFrame:
    """Return one row of features per window for both axes."""
    shaft_hz = condition_of(recording.bearing_id).shaft_hz
    batches = []
    for start in range(0, recording.n_windows, BATCH_WINDOWS):
        window = slice(start, start + BATCH_WINDOWS)
        columns = {
            f"{prefix}_{name}": values
            for prefix, signal in (("h", recording.horizontal), ("v", recording.vertical))
            for name, values in _axis_features(signal[window], shaft_hz).items()
        }
        batches.append(pl.DataFrame(columns))
    features = pl.concat(batches)
    return features.with_columns(
        pl.Series("elapsed_s", recording.elapsed_s),
        pl.Series("temperature_c", recording.temperature.astype(np.float64)),
    )


def feature_names(frame: pl.DataFrame) -> dict[str, list[str]]:
    """Group feature columns by family, counted from the data itself."""
    families: dict[str, list[str]] = {
        "time": [], "spectrum": [], "lines": [], "envelope": [], "wavelet": [],
        "spectrogram": [], "other": [],
    }  # fmt: skip
    spectrum = {"centroid_hz", "spectral_entropy", "spectral_kurtosis"}
    for column in frame.columns:
        axis, _, name = column.partition("_")
        if axis == "band":
            families["spectrogram"].append(column)
        elif axis not in {"h", "v"}:
            families["other"].append(column)
        elif name in spectrum:
            families["spectrum"].append(column)
        elif name.startswith("line_"):
            families["lines"].append(column)
        elif name.startswith("envelope_"):
            families["envelope"].append(column)
        elif name.startswith("wavelet_"):
            families["wavelet"].append(column)
        else:
            families["time"].append(column)
    return families
