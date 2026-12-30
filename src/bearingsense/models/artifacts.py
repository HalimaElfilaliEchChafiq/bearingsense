"""Save and load models without pickle, so that loading a file cannot run code."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Final

import lightgbm as lgb
import numpy as np
from catboost import CatBoostRegressor

from bearingsense.labels.alerts import AlertConfig
from bearingsense.labels.onset import OnsetConfig
from bearingsense.models.base import LifeModel
from bearingsense.models.classical import (
    ExponentialWear,
    GradientBoosting,
    MeanLife,
    SimilarLives,
    SymmetricTrees,
)
from bearingsense.models.conformal import ConformalBand
from bearingsense.models.explain import Explainer
from bearingsense.models.zoo import Blend

FORMAT: Final = 1
Bundle = tuple[LifeModel, ConformalBand, Explainer, OnsetConfig, AlertConfig]


class ArtifactError(RuntimeError):
    """A model file is missing, damaged or of an unknown format."""


def _write_model(  # noqa: PLR0911 - one return per kind
    folder: Path, key: str, model: LifeModel
) -> dict[str, Any]:
    if isinstance(model, Blend):
        parts = [_write_model(folder, f"{key}_{i}", part) for i, part in enumerate(model.members)]
        return {"kind": "blend", "name": model.name, "members": parts}
    if isinstance(model, GradientBoosting):
        (folder / f"{key}.txt").write_text(
            model.booster.model_to_string(), encoding="utf-8", newline="\n"
        )
        return {"kind": "lightgbm", "file": f"{key}.txt", "features": model.feature_names}
    if isinstance(model, SymmetricTrees):
        model.booster.save_model(str(folder / f"{key}.cbm"))
        return {
            "kind": "catboost", "file": f"{key}.cbm", "features": model.feature_names,
            "capped": model.capped, "seed": model.seed,
        }  # fmt: skip
    if isinstance(model, SimilarLives):
        np.savez_compressed(
            folder / f"{key}.npz",
            library=model.library.astype(np.float32),
            answers=model.answers,
            weights=model.weights,
            scale=model.scale,
        )
        return {
            "kind": "similar_lives", "file": f"{key}.npz", "windows": model.windows,
            "neighbours": model.neighbours, "stride": model.stride,
        }  # fmt: skip
    if isinstance(model, ExponentialWear):
        return {
            "kind": "exponential_wear", "windows": model.windows,
            "failure_level": model.failure_level, "longest_s": model.longest_s,
        }  # fmt: skip
    if isinstance(model, MeanLife):
        return {"kind": "mean_life", "life_s": model.life_s}
    from bearingsense.models.neural import SequenceModel  # noqa: PLC0415 - optional PyTorch

    if isinstance(model, SequenceModel):
        return model.write(folder, key)
    raise ArtifactError(f"Cannot save a model of type {type(model).__name__}")


def _read_model(  # noqa: PLR0911 - one return per kind
    folder: Path, meta: dict[str, Any]
) -> LifeModel:
    kind = meta["kind"]
    if kind == "blend":
        return Blend([_read_model(folder, part) for part in meta["members"]], meta["name"])
    if kind == "lightgbm":
        boosting = GradientBoosting()
        boosting.feature_names = list(meta["features"])
        text = (folder / meta["file"]).read_text(encoding="utf-8")
        boosting.booster = lgb.Booster(model_str=text)
        return boosting
    if kind == "catboost":
        trees = SymmetricTrees(capped=meta["capped"], seed=meta["seed"])
        trees.feature_names = list(meta["features"])
        trees.booster = CatBoostRegressor()
        trees.booster.load_model(str(folder / meta["file"]))
        return trees
    if kind == "similar_lives":
        similar = SimilarLives(meta["windows"], meta["neighbours"], meta["stride"])
        with np.load(folder / meta["file"], allow_pickle=False) as arrays:
            similar.library = arrays["library"].astype(np.float64)
            similar.answers = arrays["answers"]
            similar.weights = arrays["weights"]
            similar.scale = arrays["scale"]
        return similar
    if kind == "exponential_wear":
        curve = ExponentialWear(meta["windows"])
        curve.failure_level, curve.longest_s = meta["failure_level"], meta["longest_s"]
        return curve
    if kind == "mean_life":
        mean = MeanLife()
        mean.life_s = meta["life_s"]
        return mean
    if kind == "network":
        from bearingsense.models.neural import SequenceModel  # noqa: PLC0415 - optional PyTorch

        return SequenceModel.read(folder, meta)
    raise ArtifactError(f"Unknown model kind {kind!r}")


def _digests(folder: Path) -> dict[str, str]:
    return {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(folder.iterdir())
        if path.name != "model.json"
    }


def save_bundle(
    folder: Path,
    model: LifeModel,
    band: ConformalBand,
    onset: OnsetConfig,
    alert: AlertConfig,
) -> None:
    """Write every part and a manifest with digests."""
    folder.mkdir(parents=True, exist_ok=True)
    for stale in folder.iterdir():
        stale.unlink()
    manifest = {
        "format": FORMAT,
        "model": _write_model(folder, "model", model),
        "band": {"level": band.level, "before": band.offsets[False], "after": band.offsets[True]},
        "onset": asdict(onset),
        "alert": asdict(alert),
    }
    manifest["files"] = _digests(folder)
    (folder / "model.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def load_bundle(folder: Path) -> Bundle:
    """Read a bundle written by :func:`save_bundle` after checking its digests."""
    path = folder / "model.json"
    if not path.exists():
        raise ArtifactError(f"No model in {folder}. Run `bearingsense train` first.")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("format") != FORMAT:
        raise ArtifactError(f"Unsupported model format in {path}")
    if _digests(folder) != manifest["files"]:
        raise ArtifactError(f"Model files in {folder} do not match their digests")
    band = ConformalBand(manifest["band"]["level"])
    band.offsets = {
        False: tuple(manifest["band"]["before"]),
        True: tuple(manifest["band"]["after"]),
    }
    model = _read_model(folder, manifest["model"])
    return (
        model,
        band,
        Explainer(model),
        OnsetConfig(**manifest["onset"]),
        AlertConfig(**manifest["alert"]),
    )
