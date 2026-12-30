import numpy as np
import pytest

from bearingsense.data.synthetic import SyntheticSpec, generate
from bearingsense.evaluation.crossval import coverage_of, cross_validate, nested_bands, summary
from bearingsense.evaluation.metrics import cutoff_windows, evaluate_life, warning_outcome
from bearingsense.features.signal import extract
from bearingsense.models.base import Run
from bearingsense.models.classical import (
    ExponentialWear,
    GradientBoosting,
    MeanLife,
    SimilarLives,
    SymmetricTrees,
)
from bearingsense.models.conformal import CalibrationSet, ConformalBand, weighted_quantile
from bearingsense.models.inputs import tabular
from bearingsense.models.zoo import Blend, factory


@pytest.fixture(scope="module")
def runs() -> list[Run]:
    lives = [("Bearing1_1", 180, 0.6), ("Bearing2_1", 220, 0.7), ("Bearing3_1", 160, 0.55)]
    return [
        Run(name, extract(generate(SyntheticSpec(name, n, onset, seed=n))))
        for name, n, onset in lives
    ]


def small_pair() -> Blend:
    return Blend([SymmetricTrees({"iterations": 20}, capped=capped) for capped in (False, True)])


CLASSICAL = [
    MeanLife, ExponentialWear, SimilarLives, lambda: GradientBoosting(rounds=20), small_pair,
]  # fmt: skip


@pytest.mark.parametrize("build", CLASSICAL)
@pytest.mark.parametrize("cut", [40, 100, 150])
def test_predictions_do_not_use_the_future(runs, build, cut):
    model = build()
    model.fit(runs[:2])
    full = model.predict(runs[2])
    np.testing.assert_allclose(model.predict(runs[2].until(cut)), full[:cut], rtol=1e-6)


@pytest.mark.parametrize("build", CLASSICAL)
def test_predictions_are_positive_and_finite(runs, build):
    model = build()
    model.fit(runs[:2])
    predicted = model.predict(runs[2])
    assert np.isfinite(predicted).all()
    assert (predicted > 0).all()


def test_inputs_are_named_unique_and_causal(runs):
    values, names = tabular(runs[0])
    assert values.shape == (180, len(names))
    assert len(set(names)) == len(names)
    np.testing.assert_allclose(tabular(runs[0].until(90))[0], values[:90], atol=1e-7)


def test_unfinished_run_has_no_target(runs):
    with pytest.raises(ValueError, match="not failed"):
        _ = runs[0].until(50).target_s


def test_blend_is_the_geometric_mean(runs):
    members = [MeanLife(), ExponentialWear()]
    blend = Blend(members)
    blend.fit(runs[:2])
    expected = np.sqrt(members[0].predict(runs[2]) * members[1].predict(runs[2]))
    np.testing.assert_allclose(blend.predict(runs[2]), expected)
    with pytest.raises(ValueError, match="member"):
        Blend([])


def test_unknown_model():
    with pytest.raises(KeyError, match="nope"):
        factory("nope")


def test_cross_validation_reports_every_bearing(runs):
    held_out = cross_validate(factory("mean_life"), runs)
    assert set(held_out) == {run.bearing_id for run in runs}
    assert 0 <= summary(held_out)["score_mean"] <= 1
    bands = nested_bands(factory("mean_life"), runs, held_out, 0.9)
    assert all(0 <= value <= 1 for value in coverage_of(bands, held_out).values())


def test_a_band_never_learns_from_its_own_bearing(runs):
    seen = []

    class Spy(MeanLife):
        def fit(self, runs):
            seen.append({run.bearing_id for run in runs})
            super().fit(runs)

    held_out = cross_validate(factory("mean_life"), runs)
    before = nested_bands(Spy, runs, held_out, 0.9)
    names = {run.bearing_id for run in runs}
    assert len(seen) == len(names) * (len(names) - 1) // 2
    assert all(len(names - trained) == 2 for trained in seen)
    target = runs[0].bearing_id
    changed = [Run(target, runs[0].features[:90]), *runs[1:]]
    after = nested_bands(Spy, changed, held_out, 0.9)
    np.testing.assert_allclose(after[target], before[target])


def test_perfect_prediction_metrics():
    actual = np.arange(99, -1, -1.0) * 10
    metrics = evaluate_life("Bearing1_1", actual, actual)
    assert metrics.score == 1
    assert metrics.rmse_life_fraction == 0
    assert metrics.as_dict()["bearing_id"] == "Bearing1_1"


def test_cutoffs_exclude_the_failure_itself():
    assert cutoff_windows(100).max() < 99
    assert cutoff_windows(2).tolist() == [0]


@pytest.mark.parametrize(
    ("alert", "expected"),
    [
        (None, "missed"),
        (100, "missed"),
        (10, "early"),
        (49, "useful"),
        (89, "useful"),
        (95, "late"),
    ],
)
def test_warning_outcomes(alert, expected):
    assert warning_outcome(alert, 100) == expected


def test_weighted_quantile():
    values, weights = np.array([3.0, 1.0, 2.0]), np.array([1.0, 1.0, 2.0])
    assert weighted_quantile(values, weights, 0.25) == 1
    assert weighted_quantile(values, weights, 0.5) == 2
    assert weighted_quantile(values, weights, 1.0) == 3
    with pytest.raises(ValueError, match="value"):
        weighted_quantile(np.empty(0), np.empty(0), 0.5)


def noisy_set(name: str, n: int, seed: int) -> CalibrationSet:
    rng = np.random.default_rng(seed)
    actual = np.linspace(9000, 10, n)
    return CalibrationSet(
        name, actual, actual * np.exp(rng.normal(0, 0.4, n)), np.arange(n) > n // 2
    )


def test_band_reaches_nominal_coverage_on_exchangeable_bearings():
    band = ConformalBand(0.9).fit([noisy_set(str(i), 200 + 100 * i, i) for i in range(6)])
    new = noisy_set("new", 2000, 99)
    low, high = band.interval(new.predicted_s, new.wear_detected)
    assert ((new.actual_s >= low) & (new.actual_s <= high)).mean() == pytest.approx(0.9, abs=0.03)
    assert (low <= new.predicted_s).all()
    assert (high >= new.predicted_s).all()


def test_long_lives_do_not_dominate_the_calibration():
    short, long = noisy_set("a", 100, 0), noisy_set("b", 10_000, 1)
    shifted = CalibrationSet("b", long.actual_s, long.actual_s * 5, long.wear_detected)
    band = ConformalBand(0.8).fit([short, shifted])
    assert band.offsets[True][1] > 0.2


def test_band_input_errors():
    with pytest.raises(ValueError, match="level"):
        ConformalBand(1.0)
    with pytest.raises(ValueError, match="calibration"):
        ConformalBand().fit([])
    with pytest.raises(RuntimeError, match="fit"):
        ConformalBand().interval(np.ones(1), np.ones(1, dtype=bool))
