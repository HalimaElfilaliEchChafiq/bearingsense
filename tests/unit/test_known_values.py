"""Core calculations checked against values worked out by hand."""

import numpy as np
import polars as pl
import pytest

from bearingsense.copilot.guard import quantities
from bearingsense.data.quality import flat_line_mask
from bearingsense.evaluation.metrics import cutoff_windows, evaluate_life
from bearingsense.evaluation.protocol import bootstrap_interval
from bearingsense.labels.onset import OnsetConfig, detect_onset, health_indicator
from bearingsense.models.conformal import CalibrationSet, ConformalBand


def test_cutoffs_cover_the_second_half_of_a_life():
    assert cutoff_windows(101).tolist() == [50, 55, 60, 65, 70, 75, 80, 85, 90, 95]
    assert cutoff_windows(2).tolist() == [0]


def test_error_uses_the_second_half_and_twice_the_life_at_most():
    actual = np.arange(9, -1, -1) * 10.0  # ten snapshots, 100 s
    predicted = actual.copy()
    predicted[:5] += 50  # ignored, this is the first half
    predicted[5:9] += [10, 20, 10, 1000]  # the last one counts as 200 s
    error = np.array([10, 20, 10, 200 - 10]) / 100
    result = evaluate_life("a", actual, predicted)
    assert result.rmse_life_fraction == pytest.approx(np.sqrt(np.mean(error**2)))


def test_log_error_is_the_median_ratio():
    actual = np.arange(100, 0, -1) * 10.0
    result = evaluate_life("a", actual, actual * 2)
    assert result.median_absolute_log_error == pytest.approx(np.log(2))


def test_band_differs_before_and_after_wear():
    ratio = np.array([4.0, 4.0, 0.5, 0.5])
    worn = np.array([False, False, True, True])
    band = ConformalBand(0.9).fit([CalibrationSet("a", 1000 * ratio, np.full(4, 1000.0), worn)])
    low, high = band.interval(np.array([100.0, 100.0]), np.array([False, True]))
    np.testing.assert_allclose(low, [100, 50])
    np.testing.assert_allclose(high, [400, 100])


def test_band_without_any_worn_example_uses_all_errors():
    sets = [
        CalibrationSet("a", np.array([2000.0]), np.array([1000.0]), np.array([False])),
        CalibrationSet("b", np.array([500.0] * 9), np.array([1000.0] * 9), np.array([False] * 9)),
    ]
    band = ConformalBand(0.9).fit(sets)
    low, high = band.interval(np.array([100.0]), np.array([True]))
    np.testing.assert_allclose([low[0], high[0]], [50, 200])


def test_health_level_is_the_log_of_the_vibration_ratio():
    config = OnsetConfig(baseline_windows=10, smoothing_span=1.0)
    loud = np.r_[np.ones(10), 3 * np.ones(5)]
    frame = pl.DataFrame({"h_rms": 3 * loud, "v_rms": 4 * loud})
    level = health_indicator(frame, config)
    np.testing.assert_allclose(level[:10], 0, atol=1e-9)
    np.testing.assert_allclose(level[10:], np.log(3), atol=1e-6)


@pytest.mark.parametrize(("raised", "expected"), [(4, None), (5, 24)])
def test_wear_needs_five_raised_snapshots_in_a_row(raised, expected):
    config = OnsetConfig(baseline_windows=10)
    level = np.zeros(40)
    level[20 : 20 + raised] = 1.0
    assert detect_onset(level, config) == expected


def test_flat_line_limit():
    moving = np.tile([0.0, 1.0], 100)
    almost, flat = moving.copy(), moving.copy()
    almost[10:74], flat[10:76] = 5.0, 5.0
    assert flat_line_mask(np.stack([moving, almost, flat])).tolist() == [False, False, True]


def test_bootstrap_interval_is_repeatable_and_narrows_with_the_level():
    values = np.arange(11.0)
    wide, narrow = bootstrap_interval(values, level=0.95), bootstrap_interval(values, level=0.5)
    assert wide == bootstrap_interval(values, level=0.95)
    assert wide[0] < narrow[0] < 5 < narrow[1] < wide[1]
    # The mean of 11 draws has a standard error of 0.953.
    assert wide == pytest.approx((5 - 1.96 * 0.953, 5 + 1.96 * 0.953), abs=0.15)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1 h 5 min, then 7 min", ["1 h 05 min", "7 min"]),
        ("3 h and 4 min", ["3 h 04 min"]),
        ("Between one bearing and two hours", ["2 h"]),
        ("5", ["5"]),
    ],
)
def test_quantities_join_hours_and_minutes(text, expected):
    assert quantities(text) == expected
