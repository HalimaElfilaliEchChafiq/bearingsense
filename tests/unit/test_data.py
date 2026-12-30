import json
import zipfile
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from bearingsense.data import prepare
from bearingsense.data.catalog import (
    ALL_BEARINGS,
    CONDITIONS,
    GEOMETRY,
    LEARNING_BEARINGS,
    TEST_BEARINGS,
    condition_of,
    split_of,
)
from bearingsense.data.quality import check_and_repair, flat_line_mask
from bearingsense.data.raw import detect_separator, read_folder
from bearingsense.data.recording import Recording, RecordingError
from bearingsense.data.synthetic import SyntheticSpec, generate, generate_fleet


def write_raw(folder: Path, separator: str, windows: int = 3, temperature: bool = True) -> None:
    folder.mkdir(parents=True)
    rng = np.random.default_rng(0)
    for index in range(1, windows + 1):
        rows = [
            separator.join(["9", "39", "39", "65664", f"{a:.3f}", f"{b:.3f}"])
            for a, b in rng.normal(size=(2560, 2))
        ]
        (folder / f"acc_{index:05d}.csv").write_text("\n".join(rows))
    if temperature:
        line = separator.join(["9", "39", "39", "0", "61.5"])
        (folder / "temp_00001.csv").write_text("\n".join([line] * 600))


def test_catalog_splits_are_disjoint_and_complete():
    assert len(ALL_BEARINGS) == 17
    assert not set(LEARNING_BEARINGS) & set(TEST_BEARINGS)
    assert split_of("Bearing1_1") == "learning"
    assert split_of("Bearing3_3") == "test"
    with pytest.raises(ValueError, match="Unknown bearing"):
        split_of("Bearing9_9")


@pytest.mark.parametrize(
    ("name", "rpm"), [("Bearing1_3", 1800), ("Bearing2_1", 1650), ("Bearing3_2", 1500)]
)
def test_condition_of(name, rpm):
    assert condition_of(name).speed_rpm == rpm


@pytest.mark.parametrize("name", ["Bearing4_1", "bearing1_1", "BearingX_1", ""])
def test_condition_of_rejects_bad_names(name):
    with pytest.raises(ValueError, match=r"bearing|condition"):
        condition_of(name)


def test_characteristic_frequencies_match_hand_calculation():
    lines = GEOMETRY.characteristic_frequencies(CONDITIONS[1].shaft_hz)
    assert lines["bpfo"] == pytest.approx(168.34, abs=0.01)
    assert lines["bpfi"] == pytest.approx(221.66, abs=0.01)
    assert lines["bpfo"] + lines["bpfi"] == pytest.approx(13 * 30)
    assert lines["ftf"] * 13 == pytest.approx(lines["bpfo"])


@pytest.mark.parametrize("separator", [",", ";", "\t"])
def test_reader_detects_separator(tmp_path, separator):
    write_raw(tmp_path / "Bearing1_4", separator)
    recording = read_folder(tmp_path / "Bearing1_4")
    assert recording.horizontal.shape == (3, 2560)
    assert np.isfinite(recording.horizontal).all()
    assert detect_separator(tmp_path / "Bearing1_4" / "acc_00001.csv") == separator


def test_unknown_separator_is_an_error(tmp_path):
    path = tmp_path / "acc_00001.csv"
    path.write_text("1|2|3")
    with pytest.raises(RecordingError, match="separator"):
        detect_separator(path)


def test_empty_folder_is_an_error(tmp_path):
    with pytest.raises(RecordingError, match="No acc_"):
        read_folder(tmp_path)


def test_temperature_uses_completed_minutes_only(tmp_path):
    write_raw(tmp_path / "Bearing1_1", ",", windows=8)
    temperature = read_folder(tmp_path / "Bearing1_1").temperature
    assert np.isnan(temperature[:6]).all()
    assert temperature[6:] == pytest.approx([61.5, 61.5])


def test_short_window_is_padded_then_flagged(tmp_path):
    folder = tmp_path / "Bearing1_1"
    write_raw(folder, ",", windows=2, temperature=False)
    path = folder / "acc_00002.csv"
    path.write_text("\n".join(path.read_text().split("\n")[:1000]))
    recording = read_folder(folder)
    assert np.isnan(recording.horizontal[1, 1000:]).all()
    clean, report = check_and_repair(recording)
    assert report.unusable_windows == 1
    np.testing.assert_array_equal(clean.horizontal[1], clean.horizontal[0])


def test_lost_first_windows_are_dropped(worn):
    signal = worn.horizontal.copy()
    signal[:3] = np.nan
    signal[10] = np.nan
    lost = Recording(worn.bearing_id, signal, worn.vertical, worn.temperature)
    clean, report = check_and_repair(lost)
    assert report.unusable_windows == 4
    np.testing.assert_array_equal(clean.horizontal[0], worn.horizontal[3])
    np.testing.assert_array_equal(clean.horizontal[7], worn.horizontal[9])
    assert len(clean.temperature) == clean.n_windows == worn.n_windows - 3
    dead = Recording(worn.bearing_id, np.full_like(signal, np.nan), worn.vertical, worn.temperature)
    with pytest.raises(RecordingError, match="no usable window"):
        check_and_repair(dead)


def test_parquet_round_trip(tmp_path, worn):
    path = tmp_path / "x.parquet"
    worn.save(path)
    loaded = Recording.load(path)
    assert loaded.bearing_id == worn.bearing_id
    np.testing.assert_array_equal(loaded.horizontal, worn.horizontal)
    np.testing.assert_array_equal(loaded.vertical, worn.vertical)
    np.testing.assert_array_equal(loaded.temperature, worn.temperature)


def test_missing_file_explains_what_to_run(tmp_path):
    with pytest.raises(RecordingError, match="data prepare"):
        Recording.load(tmp_path / "absent.parquet")


def test_recording_rejects_mismatched_shapes():
    ones = np.ones((2, 4), dtype=np.float32)
    with pytest.raises(RecordingError, match="same"):
        Recording("Bearing1_1", ones, ones[:1], np.ones(2, dtype=np.float32))
    with pytest.raises(RecordingError, match="temperature"):
        Recording("Bearing1_1", ones, ones, np.ones(3, dtype=np.float32))


def test_impulses_survive_quality_checks(worn):
    clean, report = check_and_repair(worn)
    np.testing.assert_array_equal(clean.horizontal, worn.horizontal)
    assert report.out_of_range_samples == report.unusable_windows == 0


def test_glitches_are_repaired_from_neighbours(worn):
    signal = worn.horizontal.copy()
    signal[5, 100] = np.nan
    signal[6, 200] = 5000
    clean, report = check_and_repair(
        Recording("Bearing1_1", signal, worn.vertical, worn.temperature)
    )
    assert report.missing_samples == 1
    assert report.out_of_range_samples == 1
    assert clean.horizontal[5, 100] == pytest.approx((signal[5, 99] + signal[5, 101]) / 2)
    assert abs(clean.horizontal[6, 200]) < 100


def test_flat_window_is_replaced_by_the_past(worn):
    signal = worn.horizontal.copy()
    signal[10, 500:700] = 0.25
    clean, report = check_and_repair(
        Recording("Bearing1_1", signal, worn.vertical, worn.temperature)
    )
    assert report.flat_windows == 1
    np.testing.assert_array_equal(clean.horizontal[10], worn.horizontal[9])


def test_flat_line_mask_on_short_windows():
    assert not flat_line_mask(np.zeros((2, 10), dtype=np.float32)).any()


@given(cut=st.integers(min_value=2, max_value=39))
def test_repair_never_uses_the_future(cut):
    recording = generate(SyntheticSpec("Bearing1_1", n_windows=40, seed=1))
    signal = recording.horizontal.copy()
    signal[[3, 11, 30], :500] = np.nan
    damaged = Recording("Bearing1_1", signal, recording.vertical, recording.temperature)
    full, _ = check_and_repair(damaged)
    partial, _ = check_and_repair(damaged.until(cut))
    np.testing.assert_array_equal(full.horizontal[:cut], partial.horizontal)


def test_synthetic_life_gets_worse_and_is_reproducible():
    spec = SyntheticSpec("Bearing2_1", n_windows=50, seed=7)
    first, second = generate(spec), generate(spec)
    np.testing.assert_array_equal(first.horizontal, second.horizontal)
    assert first.horizontal[-1].std() > 3 * first.horizontal[0].std()
    with pytest.raises(ValueError, match="onset_fraction"):
        generate(SyntheticSpec("Bearing2_1", onset_fraction=1.0))


def test_fleet_covers_every_condition():
    fleet = generate_fleet(n_windows=20)
    assert {condition_of(name).id for name in fleet} == {1, 2, 3}


def make_archive(path: Path, names: list[str]) -> None:
    with zipfile.ZipFile(path, "w") as bundle:
        for name in names:
            bundle.writestr(name, "9,39,39,1,0.1,0.2\n")


def test_extract_keeps_recordings_and_digest_ignores_root_folder(tmp_path):
    make_archive(tmp_path / "a.zip", ["one/Learning_set/Bearing1_1/acc_00001.csv", "one/readme.md"])
    make_archive(tmp_path / "b.zip", ["two/Learning_set/Bearing1_1/acc_00001.csv"])
    assert prepare.member_digest(tmp_path / "a.zip") == prepare.member_digest(tmp_path / "b.zip")
    root = prepare.extract(tmp_path / "a.zip", tmp_path / "raw")
    assert [p.name for p in root.rglob("*.*")] == ["acc_00001.csv"]


def test_digest_covers_the_content(tmp_path):
    name = "one/Learning_set/Bearing1_1/acc_00001.csv"
    make_archive(tmp_path / "a.zip", [name])
    with zipfile.ZipFile(tmp_path / "b.zip", "w") as bundle:
        bundle.writestr(name, "9,39,39,1,0.1,0.3\n")
    assert prepare.member_digest(tmp_path / "a.zip") != prepare.member_digest(tmp_path / "b.zip")


def test_extract_refuses_escaping_paths(tmp_path):
    make_archive(tmp_path / "a.zip", ["../../evil.csv"])
    with pytest.raises(RecordingError, match="Unsafe"):
        prepare.extract(tmp_path / "a.zip", tmp_path / "raw")


def test_convert_writes_manifest(tmp_path):
    write_raw(tmp_path / "raw" / "Learning_set" / "Bearing1_1", ",")
    write_raw(tmp_path / "raw" / "Full_Test_Set" / "Bearing1_4", ";")
    prepare.convert_all(tmp_path / "raw", tmp_path / "out", 1, ["Bearing1_1", "Bearing1_4"])
    manifest = json.loads((tmp_path / "out" / "manifest.json").read_text())
    assert set(manifest) == {"Bearing1_1", "Bearing1_4"}
    path = tmp_path / "out" / "Bearing1_4.parquet"
    assert manifest["Bearing1_4"]["sha256"] == prepare.sha256_of(path)


def test_download_keeps_existing_archive(tmp_path):
    path = tmp_path / "a.zip"
    path.write_bytes(b"x")
    assert prepare.download(path, "http://invalid.invalid") == path
