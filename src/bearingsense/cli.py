"""Command line entry point."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Annotated, Any, Final

import typer
import uvicorn

from bearingsense.config import Settings, get_settings, load_experiment
from bearingsense.data import prepare
from bearingsense.data.catalog import CUT_WINDOWS, LEARNING_BEARINGS, TEST_BEARINGS
from bearingsense.data.recording import Recording
from bearingsense.data.synthetic import SyntheticSpec, generate, generate_fleet
from bearingsense.experiments import assistant, benchmark, final, report, selection
from bearingsense.features import store
from bearingsense.features.signal import feature_names
from bearingsense.models.base import Run
from bearingsense.models.zoo import SELECTED, factory
from bearingsense.serving.app import State, create_app, load_state
from bearingsense.serving.predictor import Predictor
from bearingsense.serving.store import (
    Asset,
    display_signals,
    load_assets,
    publishable,
    replace_assets,
)

app = typer.Typer(no_args_is_help=True, help="BearingSense command line.")
data_app = typer.Typer(no_args_is_help=True, help="Get and convert recordings.")
features_app = typer.Typer(no_args_is_help=True, help="Compute signal features.")
app.add_typer(data_app, name="data")
app.add_typer(features_app, name="features")

APPLICATION: Final = "bearingsense.serving.app:create_app"
DEFAULT_EXPERIMENT: Final = Path("configs/experiment.yaml")
SAMPLE_LIVES: Final = (
    ("Bearing1_1", 260, 0.62), ("Bearing1_2", 180, 0.55), ("Bearing2_1", 230, 0.70),
    ("Bearing2_2", 200, 0.50), ("Bearing3_1", 170, 0.75), ("Bearing3_2", 280, 0.66),
)  # fmt: skip
SAMPLE_FLEET: Final = (
    ("Bearing1_3", 240, 0.60, 0.90), ("Bearing1_5", 210, 0.70, 0.55),
    ("Bearing2_3", 250, 0.55, 0.75), ("Bearing2_6", 190, 0.65, 0.95),
    ("Bearing3_3", 220, 0.72, 0.40),
)  # fmt: skip
Experiment = Annotated[Path, typer.Option(help="Experiment file.")]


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


def _runs(settings: Settings, bearings: tuple[str, ...]) -> list[Run]:
    frames = store.load_features(settings.features_dir, bearings)
    return [Run(name, frame) for name, frame in frames.items()]


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _train(settings: Settings, level: float) -> final.Training:
    runs = _runs(settings, LEARNING_BEARINGS)
    training = final.train(SELECTED, runs, level, settings.device)
    training.predictor.save(settings.artifacts_dir / "model")
    return training


@app.command("select")
def select(
    experiment: Experiment = DEFAULT_EXPERIMENT,
    jobs: int = 3,
    models: Annotated[list[str] | None, typer.Option("--model")] = None,
) -> None:
    """Compare the candidates by leaving out one learning bearing at a time."""
    settings, config = get_settings(), load_experiment(experiment)
    runs = _runs(settings, LEARNING_BEARINGS)
    names = models or list(selection.CANDIDATES)
    results = selection.compare(names, runs, config.interval_level, jobs, settings.device)
    if models is None:
        results["gru"]["interval_methods"] = selection.interval_comparison(
            "gru", runs, config.interval_level, settings.device
        )
    path = settings.artifacts_dir / "selection.json"
    known = json.loads(path.read_text(encoding="utf-8")) if models and path.exists() else {}
    _write_json(path, known | results)
    report.track(results, settings.artifacts_dir / "tracking")
    for name, values in results.items():
        typer.echo(f"{name}: score {values['score_mean']:.3f} +- {values['score_std']:.3f}")


@app.command("train")
def train(experiment: Experiment = DEFAULT_EXPERIMENT) -> None:
    """Fit the selected model on the learning bearings and calibrate its band."""
    settings = get_settings()
    _train(settings, load_experiment(experiment).interval_level)
    typer.echo(f"Model ready in {settings.artifacts_dir / 'model'}")
    typer.echo("The console uses it after `bearingsense evaluate`.")


@app.command("evaluate")
def evaluate(experiment: Experiment = DEFAULT_EXPERIMENT, compare: bool = True) -> None:
    """Evaluate on the official test bearings and prepare the console."""
    settings, config = get_settings(), load_experiment(experiment)
    selected = settings.artifacts_dir / "selection.json"
    if not selected.exists():
        raise typer.BadParameter("Run `bearingsense select` first.")
    results = json.loads(selected.read_text(encoding="utf-8"))
    training = _train(settings, config.interval_level)
    predictor = training.predictor
    others = [name for name in results if name != SELECTED] if compare else []
    fitted = final.fit_all(others, _runs(settings, LEARNING_BEARINGS), settings.device)
    runs = final.official_lives(_runs(settings, TEST_BEARINGS))
    document = report.assemble(
        "pronostia", SELECTED, results, final.evaluate_test(training, fitted, runs)
    )
    _write_json(settings.artifacts_dir / "report.json", document)
    (settings.artifacts_dir / "results.md").write_text(
        report.to_markdown(document), encoding="utf-8"
    )

    def shown(run: Run) -> Asset:
        recording = Recording.load(settings.recordings_dir / f"{run.bearing_id}.parquet")
        return Asset(
            predictor.timeline_of(run),
            display_signals(recording.until(len(run))),
            CUT_WINDOWS[run.bearing_id] - 1,
        )

    replace_assets(settings.artifacts_dir / "assets", map(shown, runs))
    typer.echo(report.to_markdown(document))


@app.command("sample")
def sample(experiment: Experiment = DEFAULT_EXPERIMENT) -> None:
    """Prepare the console with synthetic bearings: no download, a minute or two."""
    settings, config = get_settings(), load_experiment(experiment)
    empty = Predictor.features_only()
    learning = [
        empty.run_of(generate(SyntheticSpec(name, windows, onset, seed=i)), complete=True)
        for i, (name, windows, onset) in enumerate(SAMPLE_LIVES)
    ]
    training = final.train(SELECTED, learning, config.interval_level, settings.device)
    predictor = training.predictor
    predictor.save(settings.artifacts_dir / "model")
    fleet = []
    for i, (name, windows, onset, now) in enumerate(SAMPLE_FLEET):
        recording = generate(SyntheticSpec(name, windows, onset, seed=100 + i))
        line = predictor.timeline(recording, complete=True)
        fleet.append(Asset(line, display_signals(recording), int(now * windows)))
    replace_assets(settings.artifacts_dir / "assets", fleet)
    names = ["mean_life", "exponential_wear", "similar_lives"]
    results = selection.compare(names, learning, config.interval_level, 1, settings.device)
    results[SELECTED] = selection.describe(
        factory(SELECTED, settings.device), training.held_out, learning, config.interval_level
    )
    _write_json(
        settings.artifacts_dir / "report.json", report.assemble("synthetic", SELECTED, results, {})
    )
    typer.echo(f"Synthetic sample ready in {settings.artifacts_dir}")


@app.command("publish")
def publish() -> None:
    """Copy the results that may be shared: predictions and spectra, never waveforms."""
    settings = get_settings()
    source, target = settings.artifacts_dir, settings.published_dir
    if not all((source / name).exists() for name in ("assets", "model/model.json", "report.json")):
        raise typer.BadParameter("No results of your own yet. Run `bearingsense evaluate` first.")
    replace_assets(target / "assets", map(publishable, load_assets(source / "assets").values()))
    shutil.rmtree(target / "model", ignore_errors=True)
    shutil.copytree(source / "model", target / "model")
    shutil.copy(source / "report.json", target / "report.json")
    typer.echo(f"Shareable results ready in {target}")


@app.command("ask")
def ask(output: Path) -> None:
    """Measure the configured assistant on the fixed questions."""
    settings = get_settings()
    state = load_state(settings)
    if state.assistant.model is None:
        raise typer.BadParameter("Set BEARINGSENSE_LLM_BASE_URL and BEARINGSENSE_LLM_MODEL first.")
    questions = assistant.load_questions()
    index = state.assistant.index
    result = assistant.measure(index, state.assistant.model, questions)
    result["model"] = settings.llm_model
    result["retrieval_recall_at_3"] = assistant.retrieval_recall(index, questions)
    _write_json(output, result)
    typer.echo(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=2))


@app.command("bench")
def bench(output: Path = Path("artifacts/benchmark.json"), port: int = 8385) -> None:
    """Time features, models, the API and the replay on this machine."""
    result = benchmark.run_all(load_state(get_settings()), port)
    benchmark.write(result, output)
    typer.echo(json.dumps(result, indent=2))


@app.command("serve")
def serve(host: str = "127.0.0.1", port: int = 8380) -> None:
    """Start the API and the console."""
    uvicorn.run(APPLICATION, factory=True, host=host, port=port)


@app.command("openapi")
def openapi(path: Path) -> None:
    """Write the API description used to generate the console's types."""
    document = create_app(get_settings(), State()).openapi()
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8", newline="\n")
    typer.echo(f"API description written to {path}")
