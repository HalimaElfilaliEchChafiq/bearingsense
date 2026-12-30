"""Assemble, trace and print the evaluation report."""

from __future__ import annotations

import platform
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import structlog

from bearingsense.models.zoo import BASELINES, LABELS

log = structlog.get_logger(__name__)

SYNTHETIC_PROTOCOL: Final = (
    "Generated signals that only show how the product works. Each of six generated lives was "
    "left out in turn; these numbers say nothing about real bearings."
)
PROTOCOL: Final = (
    "Every choice was made by leaving out one of the six learning bearings at a time. "
    "The eleven official test bearings were evaluated once, after the choices were fixed."
)


def _git(*arguments: str) -> str | None:
    try:
        done = subprocess.run(  # noqa: S603 - fixed program and arguments
            ["git", *arguments],  # noqa: S607
            capture_output=True, text=True, check=True, timeout=10,
        )  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip()


def code_version() -> str:
    """Return the commit, marked when files differ from it; git errors are not hidden."""
    commit = _git("rev-parse", "--short", "HEAD")
    changes = _git("status", "--porcelain", "--untracked-files=no")
    if commit is None or changes is None:
        return "unknown"
    return f"{commit} with local changes" if changes else commit


def hardware() -> str:
    """Name the processor and the GPU, when PyTorch sees one."""
    name = platform.processor() or platform.machine()
    try:
        import torch  # noqa: PLC0415 - optional
    except ImportError:
        return name
    return f"{name}; {torch.cuda.get_device_name(0)}" if torch.cuda.is_available() else name


def assemble(
    origin: str, final: str, selection: dict[str, dict[str, Any]], test: dict[str, Any]
) -> dict[str, Any]:
    """Build the document stored in ``report.json`` and shown in the model lab."""
    return {
        "origin": origin,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": code_version(),
        "hardware": hardware(),
        "protocol": PROTOCOL if test else SYNTHETIC_PROTOCOL,
        "final": {"name": final, "label": LABELS.get(final, final)},
        "models": [
            {
                "name": name,
                "label": LABELS.get(name, name),
                "baseline": name in BASELINES,
                "learning": values,
            }
            for name, values in selection.items()
        ],
        "test": test,
    }


def track(selection: dict[str, dict[str, Any]], directory: Path) -> None:
    """Log one MLflow run per candidate, when MLflow is installed."""
    try:
        import mlflow  # noqa: PLC0415 - optional
    except ImportError:
        log.info("mlflow_not_installed")
        return
    directory.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(f"sqlite:///{(directory / 'mlflow.db').as_posix()}")
    mlflow.set_experiment("bearingsense-selection")
    for name, values in selection.items():
        with mlflow.start_run(run_name=name):
            mlflow.set_tag("commit", code_version())
            mlflow.log_param("model", name)
            mlflow.log_metrics({k: v for k, v in values.items() if isinstance(v, float)})
            mlflow.log_metrics({f"score_{k}": v for k, v in values["scores"].items()})


def to_markdown(report: dict[str, Any]) -> str:
    """Print the results tables."""
    lines = [
        "# Results", "",
        f"Data: {report['origin']}. Commit: {report['commit']}. Hardware: {report['hardware']}. "
        f"Generated: {report['generated_at']}.", "", report["protocol"], "",
        "## Learning bearings, leave one bearing out", "",
        "| Model | Score | RMSE, share of life | Median log error | Band coverage (90 % nominal) |",
        "|---|---|---|---|---|",
    ]  # fmt: skip
    for model in report["models"]:
        v = model["learning"]
        lines.append(
            f"| {model['label']} | {v['score_mean']:.3f} ± {v['score_std']:.3f} "
            f"| {v['rmse_mean']:.3f} ± {v['rmse_std']:.3f} | {v['log_error_mean']:.2f} "
            f"| {v['coverage_mean']:.0%} |"
        )
    test = report["test"]
    lines += ["", "## Official test bearings, one evaluation", "",
              "| Model | Official score | 95 % interval over bearings | Median absolute error |",
              "|---|---|---|---|"]  # fmt: skip
    lines += [
        f"| {v['label']} | {v['score']:.3f} | {v['score_low']:.3f} to {v['score_high']:.3f} "
        f"| {v['median_absolute_error_percent']:.0f} % |"
        for v in test["models"].values()
    ]
    lines += ["", "| Bearing | True, s | Predicted, s | Band, s | Error | Accuracy | Alert |",
              "|---|---|---|---|---|---|---|"]  # fmt: skip
    lines += [
        f"| {r['bearing_id']} | {r['actual_s']:.0f} | {r['predicted_s']:.0f} "
        f"| {r['low_s']:.0f} to {r['high_s']:.0f} | {r['error_percent']:.0f} % "
        f"| {r['accuracy']:.3f} | {r['warning']} |"
        for r in test["bearings"]
    ]
    c, w = test["coverage"], test["warnings"]
    total = sum(w["product"].values())
    lines += [
        "",
        f"RMSE as a share of life: {test['rmse_life_fraction']:.3f}.",
        "",
        f"Band coverage over whole lives: {c['measured']:.0%} for {c['nominal']:.0%} nominal, "
        f"95 % interval over bearings {c['low']:.0%} to {c['high']:.0%}. At the official cut-off: "
        f"{c['at_cut']['inside']} of {c['at_cut']['total']} inside "
        f"({c['at_cut']['low']:.0%} to {c['at_cut']['high']:.0%}).",
        "",
        f"Useful warnings: {w['product']['useful']} of {total}; "
        f"best fixed vibration limit: {w['fixed_limit']['useful']} of {total}.",
        "",
    ]
    return "\n".join(lines)
