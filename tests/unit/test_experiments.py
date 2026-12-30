"""Selection, final evaluation and report, on synthetic lives."""

import json

import numpy as np
import pytest
from typer.testing import CliRunner

from bearingsense import cli
from bearingsense.data.catalog import (
    CUT_WINDOWS,
    LEARNING_BEARINGS,
    OFFICIAL_RUL_S,
    TEST_BEARINGS,
    life_windows,
)
from bearingsense.data.synthetic import SyntheticSpec, generate
from bearingsense.evaluation.protocol import LeakageError
from bearingsense.experiments import benchmark, final, report, selection
from bearingsense.models.classical import (
    ExponentialWear,
    GradientBoosting,
    MeanLife,
    SimilarLives,
    SymmetricTrees,
    log_target,
)
from bearingsense.models.explain import Explainer, tree_members
from bearingsense.models.inputs import tabular
from bearingsense.models.zoo import Blend
from bearingsense.serving.app import State
from bearingsense.serving.predictor import Predictor

FEATURES = Predictor.features_only()


def small_trees() -> Blend:
    small = {"iterations": 25, "depth": 3}
    return Blend([SymmetricTrees(small), SymmetricTrees(small, capped=True)], "catboost_pair")


@pytest.fixture(scope="module")
def learning():
    lives = [("Bearing1_1", 150, 0.6), ("Bearing2_1", 180, 0.7), ("Bearing3_1", 140, 0.55)]
    return [
        FEATURES.run_of(generate(SyntheticSpec(n, w, o, seed=w)), complete=True)
        for n, w, o in lives
    ]


@pytest.fixture(scope="module")
def unseen():
    specs = [SyntheticSpec("Bearing2_7", 260, 0.7), SyntheticSpec("Bearing3_3", 470, 0.8)]
    return [FEATURES.run_of(generate(spec), complete=True) for spec in specs]


@pytest.fixture
def quick(monkeypatch):
    builders = {
        "catboost_pair": small_trees, "similar_lives": SimilarLives,
        "mean_life": MeanLife, "exponential_wear": ExponentialWear,
    }  # fmt: skip
    for module in (selection, final):
        monkeypatch.setattr(module, "factory", lambda name, device="auto": builders[name])


@pytest.fixture
def training(quick, learning):
    return final.train("catboost_pair", learning, 0.9)


def test_official_lives_end_at_the_official_failure():
    assert set(CUT_WINDOWS) == set(TEST_BEARINGS)
    assert life_windows("Bearing1_5") == 2463
    # The rig ran on after this failure: the file holds 1428 windows.
    assert life_windows("Bearing1_4") == 1173


def test_every_official_life_agrees_with_its_cut():
    for name, remaining in OFFICIAL_RUL_S.items():
        left = (life_windows(name) - CUT_WINDOWS[name]) * 10
        assert remaining <= left < remaining + 10


def test_capped_target_is_flat_until_wear_then_falls(learning):
    run = learning[0]
    assert run.onset is not None
    target = log_target(run, capped=True)
    assert np.ptp(target[: run.onset]) == 0
    assert np.all(np.diff(target[run.onset : -1]) < 0)
    np.testing.assert_allclose(target[run.onset :], log_target(run)[run.onset :])


def test_tree_contributions_sum_to_the_prediction(learning):
    for model in (SymmetricTrees({"iterations": 20}), GradientBoosting(rounds=20)):
        model.fit(learning)
        values = tabular(learning[0])[0]
        total = model.contributions(values).sum(axis=1)
        gap = np.log(model.predict(learning[0])) - total
        assert np.ptp(gap) < 1e-6  # only the constant base value differs


def test_explainer_averages_every_tree_of_a_blend(training):
    model = training.predictor.model
    assert len(tree_members(model)) == 2
    with pytest.raises(ValueError, match="no tree model"):
        Explainer(MeanLife())


def test_bundle_gives_the_same_predictions_after_loading(training, learning, tmp_path):
    training.predictor.save(tmp_path / "model")
    restored = Predictor.load(tmp_path / "model")
    before = training.predictor.timeline_of(learning[0])
    after = restored.timeline_of(learning[0])
    assert before == after


def test_training_predictions_come_from_other_bearings(training, learning):
    assert [item.bearing_id for item in training.calibration] == [r.bearing_id for r in learning]
    fitted = training.predictor.model.predict(learning[0])
    assert not np.allclose(fitted, training.calibration[0].predicted_s)


def test_final_evaluation_sees_only_the_truncated_recording(training, unseen):
    lives = final.official_lives(unseen)
    assert [len(run) for run in lives] == [life_windows(r.bearing_id) for r in unseen]
    result = final.evaluate_test(training, {}, lives)
    row = result["bearings"][0]
    cut = unseen[0].until(CUT_WINDOWS["Bearing2_7"])
    assert row["predicted_s"] == pytest.approx(training.predictor.model.predict(cut)[-1])
    assert row["low_s"] <= row["predicted_s"] <= row["high_s"]
    assert sum(result["warnings"]["product"].values()) == 2
    assert sum(item["share"] for item in result["importance"]) == pytest.approx(1, abs=1e-3)
    curve = [point["measured"] for point in result["coverage"]["curve"]]
    assert curve == sorted(curve)


def test_final_evaluation_refuses_a_learning_bearing(training, learning):
    with pytest.raises(LeakageError):
        final.evaluate_test(training, {}, [learning[0]])


def test_comparison_and_report(quick, training, learning, unseen):
    names = ["mean_life", "exponential_wear"]
    results = selection.compare(names, learning, 0.9, 1)
    results["catboost_pair"] = selection.describe(
        selection.factory("catboost_pair"), training.held_out, learning, 0.9
    )
    others = final.fit_all(names, learning)
    test = final.evaluate_test(training, others, final.official_lives(unseen))
    document = report.assemble("pronostia", "catboost_pair", results, test)
    assert set(test["models"]) == {"catboost_pair", *names}
    assert [m["baseline"] for m in document["models"]] == [True, True, False]
    text = report.to_markdown(json.loads(json.dumps(document)))
    assert "Bearing2_7" in text
    assert f"{test['models']['catboost_pair']['score']:.3f}" in text


def test_code_version_does_not_hide_git_errors(monkeypatch):
    monkeypatch.setattr(report, "_git", lambda *a: None if a[0] == "status" else "abc1234")
    assert report.code_version() == "unknown"
    monkeypatch.setattr(report, "_git", lambda *a: " M x" if a[0] == "status" else "abc1234")
    assert report.code_version() == "abc1234 with local changes"
    monkeypatch.setattr(report, "_git", lambda *a: "" if a[0] == "status" else "abc1234")
    assert report.code_version() == "abc1234"


def test_interval_methods_are_compared_on_the_same_folds(learning):
    pytest.importorskip("torch")
    from bearingsense.models.neural import NetworkConfig, SequenceModel  # noqa: PLC0415 - optional

    config = NetworkConfig(hidden=8, steps=3, batch=8, history=8)

    def build(name, device="auto"):
        return lambda: Blend([SequenceModel(config, "cpu")], "gru")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(selection, "factory", build)
        result = selection.interval_comparison("gru", learning, 0.9)
    assert 0 <= result["mc_dropout"]["coverage"] <= 1
    assert result["mc_dropout"]["median_log_width"] > 0
    assert 0 <= result["conformal"]["coverage"] <= 1
    assert result["conformal"]["median_log_width"] > 0


def test_commands_work_from_features_to_report(quick, monkeypatch, tmp_path):
    settings = cli.Settings(data_dir=tmp_path / "data", artifacts_dir=tmp_path / "artifacts")
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "TEST_BEARINGS", ("Bearing2_7", "Bearing3_3"))
    for i, name in enumerate(LEARNING_BEARINGS):
        generate(SyntheticSpec(name, 130 + 10 * i, 0.6, seed=i)).save(
            settings.recordings_dir / f"{name}.parquet"
        )
    for name, windows in (("Bearing2_7", 230), ("Bearing3_3", 434)):
        generate(SyntheticSpec(name, windows, 0.7)).save(
            settings.recordings_dir / f"{name}.parquet"
        )
    runner = CliRunner()
    names = ["--model", "mean_life", "--model", "catboost_pair", "--jobs", "1"]
    early = runner.invoke(cli.app, ["evaluate"])
    assert early.exit_code != 0
    for command in (["features", "build", "--jobs", "1"], ["select", *names], ["evaluate"]):
        done = runner.invoke(cli.app, command)
        assert done.exit_code == 0, done.output
    document = json.loads((settings.artifacts_dir / "report.json").read_text(encoding="utf-8"))
    assert document["origin"] == "pronostia"
    assert (settings.artifacts_dir / "assets" / "Bearing2_7.json").exists()
    assert (settings.artifacts_dir / "results.md").exists()


def test_sample_command_needs_no_download(quick, monkeypatch, tmp_path):
    settings = cli.Settings(data_dir=tmp_path / "data", artifacts_dir=tmp_path / "artifacts")
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    done = CliRunner().invoke(cli.app, ["sample"])
    assert done.exit_code == 0, done.output
    document = json.loads((settings.artifacts_dir / "report.json").read_text(encoding="utf-8"))
    assert document["origin"] == "synthetic"
    assert document["test"] == {}
    assert len(list((settings.artifacts_dir / "assets").glob("*.npz"))) == 5


def test_latency_percentiles_are_ordered():
    calls = []
    result = benchmark.percentiles(lambda: calls.append(1), repeats=20)
    assert len(calls) == 21
    assert 0 <= result["p50_ms"] <= result["p95_ms"] <= result["p99_ms"]


def test_benchmark_needs_a_model():
    with pytest.raises(ValueError, match="installed model"):
        benchmark.run_all(State(), 0)


def test_feature_speed_is_positive():
    assert benchmark.feature_speed(windows=40)["ms_per_window"] > 0


def test_missing_first_snapshots_never_shift_the_official_cut(learning):
    short = learning[0].until(20)
    renamed = type(short)("Bearing2_3", short.features, short.onset_config)
    with pytest.raises(ValueError, match="cut-off would shift"):
        final.official_lives([renamed])
