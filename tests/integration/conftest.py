"""A small service built from synthetic bearings."""

import pytest
from fastapi.testclient import TestClient

from bearingsense.config import Settings
from bearingsense.data.synthetic import SyntheticSpec, generate
from bearingsense.evaluation.crossval import cross_validate
from bearingsense.labels.alerts import AlertConfig
from bearingsense.labels.onset import OnsetConfig
from bearingsense.models.classical import ExponentialWear, GradientBoosting, MeanLife, SimilarLives
from bearingsense.models.conformal import ConformalBand
from bearingsense.models.explain import Explainer
from bearingsense.models.zoo import Blend
from bearingsense.serving.app import State, create_app
from bearingsense.serving.predictor import Predictor
from bearingsense.serving.store import Asset, display_signals


def build_model() -> Blend:
    return Blend(
        [GradientBoosting(rounds=20), SimilarLives(), ExponentialWear(), MeanLife()], "blend"
    )


@pytest.fixture(scope="session")
def predictor() -> Predictor:
    empty = Predictor(MeanLife(), ConformalBand(), None, OnsetConfig(), AlertConfig(600))
    lives = [("Bearing1_1", 150, 0.6), ("Bearing2_1", 180, 0.7), ("Bearing3_1", 140, 0.55)]
    runs = [
        empty.run_of(generate(SyntheticSpec(n, w, o, seed=w)), complete=True) for n, w, o in lives
    ]
    held_out = cross_validate(build_model, runs)
    band = ConformalBand().fit([item.calibration for item in held_out.values()])
    model = build_model()
    model.fit(runs)
    return Predictor(model, band, Explainer(model.members[0]), OnsetConfig(), AlertConfig(600))


@pytest.fixture(scope="session")
def state(predictor) -> State:
    assets = {}
    for name, now in (("Bearing1_3", 150), ("Bearing2_3", 40)):
        recording = generate(SyntheticSpec(name, 160, 0.6, seed=9))
        assets[name] = Asset(
            predictor.timeline(recording, complete=True), display_signals(recording), now
        )
    return State(
        assets=assets, report={"origin": "synthetic"}, predictor=predictor, origin="synthetic"
    )


@pytest.fixture(scope="session")
def client(state) -> TestClient:
    with TestClient(create_app(Settings(web_dir="absent"), state)) as test_client:
        yield test_client
