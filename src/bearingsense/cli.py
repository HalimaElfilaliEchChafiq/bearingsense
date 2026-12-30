"""Command line entry point."""

from __future__ import annotations

import typer

from bearingsense.config import get_settings
from bearingsense.data import prepare
from bearingsense.data.synthetic import generate_fleet
from bearingsense.features import store
from bearingsense.features.signal import feature_names

app = typer.Typer(no_args_is_help=True, help="BearingSense command line.")
data_app = typer.Typer(no_args_is_help=True, help="Get and convert recordings.")
features_app = typer.Typer(no_args_is_help=True, help="Compute signal features.")
app.add_typer(data_app, name="data")
app.add_typer(features_app, name="features")


@data_app.command("prepare")
def data_prepare(jobs: int = 4, keep_raw: bool = False) -> None:
    """Download the public recordings, verify them and convert them to Parquet."""
    settings = get_settings()
    archive = prepare.download(settings.archive)
    prepare.verify(archive)
    prepare.extract(archive, settings.raw_dir)
    reports = prepare.convert_all(settings.raw_dir, settings.recordings_dir, jobs)
    if not keep_raw:
        prepare.remove_raw(settings.raw_dir)
    typer.echo(f"{len(reports)} recordings ready in {settings.recordings_dir}")


@data_app.command("synthetic")
def data_synthetic(windows: int = 240, seed: int = 0) -> None:
    """Generate a small synthetic fleet instead of downloading."""
    settings = get_settings()
    for name, recording in generate_fleet(seed, windows).items():
        recording.save(settings.recordings_dir / f"{name}.parquet")
    typer.echo(f"Synthetic fleet ready in {settings.recordings_dir}")


@features_app.command("build")
def features_build(jobs: int = 6) -> None:
    """Compute features for every converted recording."""
    settings = get_settings()
    built = store.build_all(settings.recordings_dir, settings.features_dir, jobs)
    frame = store.load_features(settings.features_dir, [built[0][0]])[built[0][0]]
    for family, names in feature_names(frame).items():
        typer.echo(f"{family}: {len(names)}")
    typer.echo(f"{frame.width} features, {sum(rows for _, rows, _ in built)} windows")
