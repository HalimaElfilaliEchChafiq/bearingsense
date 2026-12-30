import numpy as np
import pytest

from bearingsense.data.synthetic import SyntheticSpec, generate
from bearingsense.serving.replay import MAX_SPEED, Command, Player, frame
from bearingsense.serving.store import Asset, display_signals, load_assets, save_asset

from .test_timeline import make


@pytest.fixture(scope="module")
def asset() -> Asset:
    recording = generate(SyntheticSpec("Bearing1_3", 20))
    return Asset(make(), display_signals(recording), now=15)


def test_extremes_keep_every_impulse(asset):
    recording = generate(SyntheticSpec("Bearing1_3", 20))
    np.testing.assert_allclose(asset.signals.high.max(1), recording.horizontal.max(1), rtol=1e-3)
    np.testing.assert_allclose(asset.signals.low.min(1), recording.horizontal.min(1), rtol=1e-3)


def test_assets_survive_the_disk(tmp_path, asset):
    save_asset(tmp_path, asset)
    loaded = load_assets(tmp_path)["Bearing1_3"]
    assert loaded.timeline == asset.timeline
    assert loaded.now == 15
    np.testing.assert_array_equal(loaded.signals.spectra, asset.signals.spectra)


def test_length_mismatch_is_refused(tmp_path, asset):
    save_asset(tmp_path, Asset(make(n=19), asset.signals, 3))
    with pytest.raises(ValueError, match="different lengths"):
        load_assets(tmp_path)


def test_player_clock():
    player = Player(100, 10, start=5, speed=100)
    player.advance(1)
    assert player.window == 5
    player.apply(Command(type="play"))
    player.advance(1)
    assert player.window == 15
    player.apply(Command(type="speed", value=1e6))
    assert player.speed == MAX_SPEED
    player.advance(10)
    assert player.finished
    assert not player.playing
    player.apply(Command(type="seek", value=1e5))
    assert player.window == 99
    player.apply(Command(type="seek", value=0))
    assert player.window == 0
    player.apply(Command(type="pause"))
    assert not player.playing


def test_frame_has_one_window(asset):
    message = frame(asset, 3, True)
    assert message["window"] == 3
    assert len(message["low"]) == len(message["high"]) == 160
