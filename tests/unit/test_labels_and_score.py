import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from bearingsense.evaluation.protocol import (
    Fold,
    LeakageError,
    binomial_interval,
    bootstrap_interval,
    leave_one_out,
)
from bearingsense.evaluation.score import accuracy, percent_error, phm_score
from bearingsense.labels.onset import OnsetConfig, detect_onset, health_indicator, threshold
from bearingsense.labels.targets import piecewise_life, remaining_life_s, stage_of

CONFIG = OnsetConfig()


def test_onset_is_found_after_the_true_start(worn_features):
    onset = detect_onset(health_indicator(worn_features, CONFIG), CONFIG)
    assert onset is not None
    assert 120 <= onset <= 165


def test_no_onset_on_a_healthy_bearing(worn_features):
    indicator = health_indicator(worn_features[:110], CONFIG)
    assert detect_onset(indicator, CONFIG) is None


def test_isolated_spike_does_not_trigger():
    indicator = np.random.default_rng(0).normal(0, 0.01, 200)
    indicator[150:153] = 3
    assert detect_onset(indicator, CONFIG) is None


@pytest.mark.parametrize("cut", [61, 130, 160, 199])
def test_detector_is_causal(worn_features, cut):
    full = health_indicator(worn_features, CONFIG)
    partial = health_indicator(worn_features[:cut], CONFIG)
    np.testing.assert_allclose(full[:cut], partial)
    np.testing.assert_allclose(threshold(full, CONFIG)[:cut], threshold(partial, CONFIG))
    onset = detect_onset(full, CONFIG)
    expected = onset if onset is not None and onset < cut else None
    assert detect_onset(partial, CONFIG) == expected


def test_remaining_life_ends_at_zero():
    np.testing.assert_array_equal(remaining_life_s(3), [20, 10, 0])


@given(st.integers(2, 300), st.integers(0, 299))
def test_piecewise_target_shape(n, onset):
    target = piecewise_life(n, onset)
    assert target[-1] == 0
    assert (np.diff(target) <= 1e-12).all()
    assert ((target >= 0) & (target <= 1)).all()
    if onset < n - 1:
        assert (target[: onset + 1] == 1).all()


def test_piecewise_edge_cases():
    assert piecewise_life(0, None).size == 0
    np.testing.assert_array_equal(piecewise_life(3, None), [1, 1, 0])


def test_stages():
    assert stage_of(False, 0.0) == "healthy"
    assert stage_of(True, 0.8) == "degrading"
    assert stage_of(True, 0.3) == "critical"


@pytest.mark.parametrize(("error", "expected"), [(0, 1.0), (20, 0.5), (-10, 0.25), (-5, 0.5)])
def test_score_matches_the_points_on_the_official_figure(error, expected):
    assert accuracy([100.0], [100.0 - error])[0] == pytest.approx(expected)


def test_score_edge_cases():
    assert phm_score([100, 200], [100, 200]) == 1
    assert percent_error([200], [100])[0] == 50
    with pytest.raises(ValueError, match="positive"):
        phm_score([0], [1])


@given(st.floats(1, 1e5), st.floats(0.01, 0.9))
def test_late_is_punished_more_than_early(actual, share):
    late, early = accuracy([actual, actual], [actual * (1 + share), actual * (1 - share)])
    assert 0 <= late < early <= 1


@given(st.lists(st.text(min_size=1), min_size=2, max_size=8, unique=True))
def test_folds_never_share_a_bearing(names):
    folds = list(leave_one_out(names))
    assert [f.held_out[0] for f in folds] == names
    assert all(not set(f.train) & set(f.held_out) for f in folds)


def test_leakage_is_refused():
    with pytest.raises(LeakageError):
        Fold(("a", "b"), ("b",))
    with pytest.raises(LeakageError):
        list(leave_one_out(["a", "a"]))


def test_binomial_interval_known_values():
    low, high = binomial_interval(9, 11)
    assert (low, high) == pytest.approx((0.4822, 0.9772), abs=1e-4)
    assert binomial_interval(0, 5)[0] == 0
    assert binomial_interval(5, 5)[1] == 1
    with pytest.raises(ValueError, match="trial"):
        binomial_interval(0, 0)


def test_bootstrap_interval_contains_the_mean():
    values = [1.0, 2.0, 3.0, 4.0]
    low, high = bootstrap_interval(values)
    assert low < 2.5 < high
    assert bootstrap_interval(values) == (low, high)
    with pytest.raises(ValueError, match="bearing"):
        bootstrap_interval([])
