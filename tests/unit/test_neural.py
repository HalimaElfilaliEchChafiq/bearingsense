import numpy as np
import pytest
import torch

from bearingsense.data.synthetic import SyntheticSpec, generate
from bearingsense.features.signal import extract
from bearingsense.features.spectrogram import SPECTROGRAM_BANDS, log_spectrogram
from bearingsense.models.base import Run
from bearingsense.models.neural import CausalConv, NetworkConfig, SequenceModel, history_index


def run_with_bands(name: str, n: int, seed: int) -> Run:
    recording = generate(SyntheticSpec(name, n, seed=seed))
    bands = log_spectrogram(recording).reshape(n, -1)
    frame = extract(recording)
    return Run(
        name, frame.with_columns(**{f"band_{i:03d}": bands[:, i] for i in range(bands.shape[1])})
    )


@pytest.fixture(scope="module")
def runs() -> list[Run]:
    return [run_with_bands("Bearing1_1", 130, 1), run_with_bands("Bearing2_1", 150, 2)]


def small(architecture):
    return SequenceModel(
        NetworkConfig(architecture=architecture, hidden=16, steps=25, history=16, batch=32), "cpu"
    )


@pytest.mark.parametrize("architecture", ["gru", "tcn", "cnn"])
def test_networks_are_causal_reproducible_and_positive(runs, architecture):
    model = small(architecture)
    model.fit(runs[:1])
    full = model.predict(runs[1])
    assert np.isfinite(full).all()
    assert (full > 0).all()
    np.testing.assert_allclose(model.predict(runs[1].until(90)), full[:90], rtol=1e-3)
    again = small(architecture)
    again.fit(runs[:1])
    np.testing.assert_allclose(again.predict(runs[1]), full, rtol=1e-4)


def test_dropout_sampling_gives_a_spread(runs):
    model = small("gru")
    model.fit(runs[:1])
    draws = model.sample(runs[1], draws=5)
    assert draws.shape == (5, 150)
    assert draws.std(axis=0).mean() > 0
    np.testing.assert_allclose(model.predict(runs[1]), model.predict(runs[1]))


def test_convolution_ignores_later_steps():
    block = CausalConv(4, 2, 0.0).eval()
    x = torch.randn(1, 4, 20)
    changed = x.clone()
    changed[:, :, 12:] = 9
    convolved = block.convolution(torch.nn.functional.pad(x, (block.padding, 0)))
    other = block.convolution(torch.nn.functional.pad(changed, (block.padding, 0)))
    torch.testing.assert_close(convolved[:, :, :12], other[:, :, :12])


def test_history_index_repeats_the_start():
    index = history_index(5, 3, 2)
    assert index.tolist() == [[0, 0, 0], [0, 0, 1], [0, 0, 2], [0, 1, 3], [0, 2, 4]]


def test_cnn_needs_bands(runs):
    plain = Run("Bearing1_1", runs[0].features.select(pl_columns(runs[0])))
    with pytest.raises(ValueError, match="bands"):
        small("cnn").fit([plain])


def pl_columns(run: Run) -> list[str]:
    return [c for c in run.features.columns if not c.startswith("band_")]


def test_spectrogram_shape_and_tone():
    recording = generate(SyntheticSpec("Bearing1_1", 12))
    bands = log_spectrogram(recording)
    assert bands.shape == (12, 2, SPECTROGRAM_BANDS)
    assert np.isfinite(bands).all()
