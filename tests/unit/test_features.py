import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays
from scipy.stats import kurtosis, linregress, skew

from bearingsense.data.catalog import SAMPLE_RATE_HZ
from bearingsense.features import signal, trend
from bearingsense.features.signal import extract, feature_names

series = arrays(np.float64, st.integers(1, 80), elements=st.floats(-50, 50))


def test_time_features_match_scipy():
    x = np.random.default_rng(0).gamma(2.0, size=(4, 512))
    got = signal.time_features(x)
    np.testing.assert_allclose(got["kurtosis"], kurtosis(x, axis=1), rtol=1e-6)
    np.testing.assert_allclose(got["skewness"], skew(x, axis=1), rtol=1e-6)
    np.testing.assert_allclose(got["rms"], x.std(axis=1))
    np.testing.assert_allclose(got["peak_to_peak"], np.ptp(x, axis=1))


def test_constant_signal_gives_finite_features():
    x = np.full((2, 256), 3.0)
    assert all(np.isfinite(v).all() for v in signal.time_features(x).values())


def test_power_spectrum_finds_a_tone():
    time = np.arange(2560) / SAMPLE_RATE_HZ
    x = 2 * np.sin(2 * np.pi * 1000 * time)[None]
    frequencies, power = signal.power_spectrum(x)
    peak = power[0].argmax()
    assert frequencies[peak] == pytest.approx(1000)
    assert np.sqrt(power[0, peak]) == pytest.approx(np.sqrt(2), rel=1e-3)


def test_envelope_recovers_the_modulation_frequency():
    time = np.arange(2560) / SAMPLE_RATE_HZ
    x = ((1 + 0.8 * np.cos(2 * np.pi * 170 * time)) * np.sin(2 * np.pi * 4000 * time))[None]
    frequencies, envelope = signal.envelope_spectrum(x)
    peak = envelope[0].argmax()
    assert frequencies[peak] == pytest.approx(170)
    assert envelope[0, peak] == pytest.approx(0.8, rel=1e-2)


def test_wavelet_bands_are_ordered_by_frequency():
    time = np.arange(2560) / SAMPLE_RATE_HZ
    low = signal.wavelet_features(np.sin(2 * np.pi * 500 * time)[None])
    high = signal.wavelet_features(np.sin(2 * np.pi * 12_000 * time)[None])
    assert max(low, key=lambda k: low[k][0]) == "wavelet_0"
    assert max(high, key=lambda k: high[k][0]) == "wavelet_7"


def test_extract_is_finite_and_grouped_without_gaps(worn_features):
    assert not worn_features.null_count().sum_horizontal()[0]
    assert np.isfinite(worn_features.to_numpy()).all()
    families = feature_names(worn_features)
    assert sum(map(len, families.values())) == worn_features.width
    assert len(families["envelope"]) == 18
    assert set(families["other"]) == {"elapsed_s", "temperature_c"}


def test_batching_does_not_change_features(worn, worn_features, monkeypatch):
    monkeypatch.setattr(signal, "BATCH_WINDOWS", 7)
    np.testing.assert_allclose(extract(worn.until(30)).to_numpy(), worn_features[:30].to_numpy())


def test_wear_raises_envelope_energy(worn_features):
    line = worn_features["h_envelope_bpfo_1"].to_numpy()
    assert line[-10:].mean() > 5 * line[:50].mean()


@given(series, st.floats(1, 30))
def test_ema_stays_within_the_past_range(values, span):
    smoothed = trend.ema(values, span)
    tolerance = 1e-9 * (1 + np.abs(values).max())
    assert (smoothed <= np.maximum.accumulate(values) + tolerance).all()
    assert (smoothed >= np.minimum.accumulate(values) - tolerance).all()


@given(series, st.data())
def test_trends_are_causal(values, data):
    cut = data.draw(st.integers(1, len(values)))
    for function in (
        lambda v: trend.ema(v, 5),
        lambda v: trend.relative_to_start(v, 10),
        lambda v: trend.expanding_baseline(v, 10)[1],
        lambda v: trend.trailing_slope(v, 12),
    ):
        np.testing.assert_allclose(function(values)[:cut], function(values[:cut]), atol=1e-7)


def test_trailing_slope_matches_regression():
    values = np.random.default_rng(1).normal(size=(50, 2)).cumsum(axis=0)
    slopes = trend.trailing_slope(values, 12)
    expected = linregress(np.arange(12), values[38:50, 1]).slope
    assert slopes[49, 1] == pytest.approx(expected)
    assert slopes[0, 0] == 0


def test_ema_of_nothing():
    assert trend.ema(np.empty(0), 3).size == 0
