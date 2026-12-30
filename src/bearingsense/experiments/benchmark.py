"""Time the parts that a user waits for."""

from __future__ import annotations

import base64
import importlib.util
import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

import httpx
import numpy as np
import uvicorn

from bearingsense.data.catalog import WINDOW_SAMPLES
from bearingsense.data.recording import Recording
from bearingsense.data.synthetic import SyntheticSpec, generate
from bearingsense.experiments.report import code_version, hardware
from bearingsense.features.signal import extract
from bearingsense.models.base import Run
from bearingsense.serving.app import State, create_app
from bearingsense.serving.predictor import Predictor

REPEATS: Final = 200
SEQUENCE_WINDOWS: Final = 300
HOST: Final = "127.0.0.1"


def percentiles(action: Callable[[], object], repeats: int = REPEATS) -> dict[str, float]:
    """Run an action many times and return its latency in milliseconds."""
    action()
    taken = []
    for _ in range(repeats):
        start = time.perf_counter()
        action()
        taken.append(1000 * (time.perf_counter() - start))
    p50, p95, p99 = np.percentile(taken, [50, 95, 99])
    return {"p50_ms": round(p50, 2), "p95_ms": round(p95, 2), "p99_ms": round(p99, 2)}


def feature_speed(windows: int = 1000) -> dict[str, float]:
    """Time the features on one process: all windows at once, then one window at a time."""
    recording = generate(SyntheticSpec("Bearing1_3", windows, 0.6, seed=1))
    singles = [
        Recording(
            recording.bearing_id,
            recording.horizontal[i : i + 1],
            recording.vertical[i : i + 1],
            recording.temperature[i : i + 1],
        )
        for i in range(windows)
    ]
    extract(recording)
    start = time.perf_counter()
    extract(recording)
    block = time.perf_counter() - start
    start = time.perf_counter()
    for single in singles:
        extract(single)
    loop = time.perf_counter() - start
    return {
        "ms_per_window": round(1000 * block / windows, 3),
        "loop_ms_per_window": round(1000 * loop / windows, 3),
    }


def model_latency(predictor: Predictor, run: Run) -> dict[str, dict[str, float]]:
    """Time one prediction for a sequence whose features are known."""
    result = {
        "installed_model_cpu": percentiles(lambda: predictor.model.predict(run.until(len(run))))
    }
    if importlib.util.find_spec("torch") is None:
        return result
    import torch  # noqa: PLC0415 - optional

    from bearingsense.models.neural import NetworkConfig, SequenceModel  # noqa: PLC0415

    for device in ("cpu", "cuda") if torch.cuda.is_available() else ("cpu",):
        network = SequenceModel(NetworkConfig(steps=300), device)
        start = time.perf_counter()
        network.fit([run])
        result[f"gru_training_{device}"] = {"seconds": round(time.perf_counter() - start, 2)}
        result[f"gru_sequence_{device}"] = percentiles(lambda n=network: n.predict(run))  # type: ignore[misc]
    return result


class Service:
    """The real server on a free port, in a thread."""

    def __init__(self, state: State, port: int) -> None:
        """Prepare the server."""
        config = uvicorn.Config(
            create_app(state=state), host=HOST, port=port, log_level="error", access_log=False
        )
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.url = f"{HOST}:{port}"

    def __enter__(self) -> Service:
        """Start and wait until it answers."""
        self.thread.start()
        while not self.server.started:
            time.sleep(0.05)
        return self

    def __exit__(self, *_: object) -> None:
        """Stop."""
        self.server.should_exit = True
        self.thread.join(timeout=10)


def replay_rate(url: str, bearing_id: str, seconds: float = 5) -> dict[str, float]:
    """Count replay updates over a real socket, with the longest gap between two."""
    from websockets.sync.client import connect  # noqa: PLC0415 - comes with uvicorn[standard]

    arrivals = []
    with connect(f"ws://{url}/api/replay/{bearing_id}?start=0&speed=600") as socket:
        socket.recv()
        socket.send(json.dumps({"type": "play"}))
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            socket.recv()
            arrivals.append(time.perf_counter())
    gaps = np.diff(arrivals)
    return {
        "updates_per_second": round(len(gaps) / float(gaps.sum()), 1),
        "longest_gap_ms": round(1000 * float(gaps.max()), 1),
    }


def request_body(windows: int) -> dict[str, Any]:
    """Return a valid prediction request."""
    recording = generate(SyntheticSpec("Bearing1_3", windows, 0.6, seed=2))

    def encode(values: Any) -> str:
        return base64.b64encode(np.asarray(values, dtype="<f4").tobytes()).decode()

    return {
        "condition_id": 1,
        "horizontal_base64": encode(recording.horizontal),
        "vertical_base64": encode(recording.vertical),
    }


def run_all(state: State, port: int) -> dict[str, Any]:
    """Run every benchmark and describe the machine."""
    if state.predictor is None:
        raise ValueError("The benchmark needs an installed model")
    recording = generate(SyntheticSpec("Bearing1_3", SEQUENCE_WINDOWS, 0.6))
    run = state.predictor.run_of(recording, complete=True)
    bearing_id = next(iter(state.assets))
    with Service(state, port) as service, httpx.Client(base_url=f"http://{service.url}") as client:
        body = request_body(SEQUENCE_WINDOWS)
        api = {
            "fleet": percentiles(lambda: client.get("/api/fleet").raise_for_status()),
            "bearing": percentiles(
                lambda: client.get(f"/api/bearings/{bearing_id}").raise_for_status(), 50
            ),
            "predict_from_raw_signal": percentiles(
                lambda: client.post("/api/predict", json=body).raise_for_status(), 30
            ),
        }
        replay = replay_rate(service.url, bearing_id)
    return {
        "commit": code_version(),
        "hardware": hardware(),
        "sequence_windows": SEQUENCE_WINDOWS,
        "samples_per_window": WINDOW_SAMPLES,
        "features": feature_speed(),
        "models": model_latency(state.predictor, run),
        "api": api,
        "replay": replay,
    }


def write(result: dict[str, Any], output: Path) -> None:
    """Save the measurements."""
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
