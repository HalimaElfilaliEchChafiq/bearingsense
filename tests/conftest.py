"""Shared fixtures built from synthetic recordings."""

import polars as pl
import pytest

from bearingsense.data.recording import Recording
from bearingsense.data.synthetic import SyntheticSpec, generate
from bearingsense.features.signal import extract


@pytest.fixture(scope="session")
def worn() -> Recording:
    return generate(SyntheticSpec("Bearing1_1", n_windows=200, onset_fraction=0.6, seed=3))


@pytest.fixture(scope="session")
def worn_features(worn: Recording) -> pl.DataFrame:
    return extract(worn)
