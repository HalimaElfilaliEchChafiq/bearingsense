import asyncio
import base64
import importlib
import json
from pathlib import Path

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.responses import Response
from starlette.websockets import WebSocketDisconnect
from typer.testing import CliRunner

from bearingsense import cli
from bearingsense.config import Settings
from bearingsense.data.synthetic import SyntheticSpec, generate
from bearingsense.experiments import benchmark
from bearingsense.models.artifacts import ArtifactError
from bearingsense.serving.app import State, create_app, load_state
from bearingsense.serving.limits import OneAtATime
from bearingsense.serving.predictor import Predictor
from bearingsense.serving.store import load_assets, publishable, replace_assets, save_asset

ROOT = Path(__file__).parents[2]


def encode(values) -> str:
    return base64.b64encode(np.asarray(values, dtype="<f4").tobytes()).decode()


def payload(windows=80, **changes):
    recording = generate(SyntheticSpec("Bearing1_3", windows, 0.6, seed=9))
    return {
        "condition_id": 1,
        "horizontal_base64": encode(recording.horizontal),
        "vertical_base64": encode(recording.vertical),
    } | changes


def test_health_and_security_headers(client):
    response = client.get("/api/health")
    assert response.json() == {
        "status": "ok", "bearings": 2, "model": "blend", "language_model": False,
    }  # fmt: skip
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("reply", [None, [], {"data": []}, {"error": "no such model"}])
def test_service_starts_without_a_working_embedding_server(monkeypatch, tmp_path, reply):
    def post(self, url, **options):
        request = httpx.Request("POST", f"http://localhost{url}")
        if reply is None:
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(200, json=reply, request=request)

    monkeypatch.setattr(httpx.Client, "post", post)
    settings = Settings(
        console_dir=tmp_path,
        llm_base_url="http://localhost:9/v1",
        llm_model="model",
        embedding_model="embedder",
    )
    state = load_state(settings)
    assert state.assistant.index.embedder is None


def test_fleet_lists_the_most_urgent_first(client):
    fleet = client.get("/api/fleet").json()
    assert fleet["origin"] == "synthetic"
    assert [row["bearing_id"] for row in fleet["bearings"]] == ["Bearing1_3", "Bearing2_3"]
    first, second = fleet["bearings"]
    assert first["stage"] != "healthy"
    assert second["last_event"] is None
    assert first["low_s"] <= first["life_s"] <= first["high_s"]
    assert len(first["drivers"]) == 3
    assert len(second["trend"]) == 41


def test_bearing_detail(client):
    detail = client.get("/api/bearings/Bearing1_3").json()
    spectra = np.frombuffer(base64.b64decode(detail["spectra_base64"]), np.uint8)
    assert spectra.size == 160 * detail["spectra_bands"]
    assert len(detail["timeline"]["life_s"]) == 160
    assert client.get("/api/bearings/Bearing9_9").status_code == 404


def test_predict_matches_the_replayed_timeline(client, state):
    recording = generate(SyntheticSpec("Bearing1_3", 160, 0.6, seed=9)).until(130)
    body = {
        "condition_id": 1,
        "horizontal_base64": encode(recording.horizontal),
        "vertical_base64": encode(recording.vertical),
    }
    result = client.post("/api/predict", json=body).json()
    timeline = state.assets["Bearing1_3"].timeline
    assert result["windows"] == 130
    assert result["life_s"] == pytest.approx(timeline.life_s[129], abs=1)
    assert result["low_s"] == pytest.approx(timeline.low_s[129], abs=1)
    assert result["wear_detected"] == (timeline.onset is not None and timeline.onset < 130)


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"condition_id": 4}, 422),
        ({"horizontal_base64": "%%%"}, 422),
        ({"horizontal_base64": ""}, 422),
        ({"horizontal_base64": encode(np.ones(100))}, 422),
        ({"horizontal_base64": encode(np.ones(2560))}, 422),
        ({"horizontal_base64": encode(np.full(2560 * 80, np.nan))}, 422),
    ],
)
def test_predict_rejects_bad_input(client, changes, status):
    assert client.post("/api/predict", json=payload(**changes)).status_code == status


def test_predict_limits_the_request_size(client, monkeypatch):
    monkeypatch.setattr("bearingsense.serving.app.MAX_WINDOWS", 10)
    assert client.post("/api/predict", json=payload()).status_code == 413


def test_errors_do_not_send_the_input_back(client):
    answer = client.post("/api/predict", json={"condition_id": "x" * 5000})
    assert answer.status_code == 422
    assert len(answer.content) < 1000


def test_oversized_bodies_are_refused_while_reading(state, monkeypatch):
    monkeypatch.setattr("bearingsense.serving.app.MAX_BODY_BYTES", 1000)
    with TestClient(create_app(state=state)) as small:
        assert small.post("/api/predict", content=b"x" * 2000).status_code == 413
        streamed = small.post("/api/predict", content=(b"x" * 400 for _ in range(5)))
        assert streamed.status_code == 413
        assert small.post("/api/predict", json={}).status_code == 422


def test_dead_sensor_is_refused(client):
    flat = encode(np.zeros(2560 * 80))
    answer = client.post("/api/predict", json=payload(horizontal_base64=flat, vertical_base64=flat))
    assert answer.status_code == 422
    assert "no usable window" in answer.json()["detail"]


def test_crashes_are_counted(state, monkeypatch):
    monkeypatch.setattr(state.assistant, "answer", lambda *_: 1 / 0)
    with TestClient(create_app(state=state), raise_server_exceptions=False) as broken:
        path = "/api/bearings/{bearing_id}/explain"
        assert (
            broken.post("/api/bearings/Bearing1_3/explain", json={"window": 9}).status_code == 500
        )
        assert f'path="{path}",status="500"' in broken.get("/metrics").text


def test_a_new_fleet_replaces_the_former_one(state, tmp_path):
    asset = state.assets["Bearing1_3"]
    replace_assets(tmp_path / "assets", [asset])
    (tmp_path / "assets" / "Bearing2_9.json").write_text("{}")
    replace_assets(tmp_path / "assets", [asset])
    assert set(load_assets(tmp_path / "assets")) == {"Bearing1_3"}
    assert [p.name for p in tmp_path.iterdir()] == ["assets"]
    with pytest.raises(ValueError, match="No bearing"):
        replace_assets(tmp_path / "assets", [])
    assert set(load_assets(tmp_path / "assets")) == {"Bearing1_3"}


def test_publishing_without_results_changes_nothing(tmp_path, monkeypatch):
    kept = tmp_path / "published" / "assets" / "kept.json"
    kept.parent.mkdir(parents=True)
    kept.write_text("{}")
    settings = Settings(artifacts_dir=tmp_path / "none", published_dir=tmp_path / "published")
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    result = CliRunner().invoke(cli.app, ["publish"])
    assert result.exit_code != 0
    assert kept.exists()


def test_large_predictions_take_turns():
    running, most = 0, 0

    async def slow(scope, receive, send):
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.05)
        running -= 1
        await Response("done")(scope, receive, send)

    async def ask(app, count):
        transport = httpx.ASGITransport(app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as http:
            replies = await asyncio.gather(*(http.post("/large") for _ in range(count)))
        return sorted(reply.status_code for reply in replies)

    assert asyncio.run(ask(OneAtATime(slow, "/large", wait_s=5), 3)) == [200, 200, 200]
    assert most == 1
    assert asyncio.run(ask(OneAtATime(slow, "/large", wait_s=0.01), 2)) == [200, 503]


def test_explanation_without_a_language_model(client):
    answer = client.post("/api/bearings/Bearing1_3/explain", json={"window": 150}).json()
    assert answer["origin"] == "template"
    assert answer["citations"]
    assert "cannot be identified" in answer["limitation"]
    too_far = client.post("/api/bearings/Bearing1_3/explain", json={"window": 999})
    assert too_far.status_code == 422


def test_work_order_as_data_and_pdf(client):
    order = client.post("/api/bearings/Bearing1_3/work-order", json={"window": 150}).json()
    assert order["status"] == "draft"
    assert order["tasks"]
    pdf = client.get("/api/bearings/Bearing1_3/work-order.pdf", params={"window": 150})
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")


def test_the_order_says_how_reliable_the_band_was(state, monkeypatch):
    coverage = {"measured": 0.594, "nominal": 0.9}
    monkeypatch.setattr(state, "report", {"test": {"coverage": coverage}})
    with TestClient(create_app(state=state)) as measured:
        order = measured.post("/api/bearings/Bearing1_3/work-order", json={"window": 150}).json()
    assert "59 % of the time, for 90 % intended" in order["reliability"]
    monkeypatch.setattr(state, "report", {"test": {}})
    with TestClient(create_app(state=state)) as unmeasured:
        order = unmeasured.post("/api/bearings/Bearing1_3/work-order", json={"window": 150}).json()
    assert order["reliability"] == ""


def test_the_printed_order_keeps_the_number_of_the_draft(client):
    order = client.post("/api/bearings/Bearing1_3/work-order", json={"window": 150}).json()
    created = "2026-01-02T03:04:05Z"
    for moment, number in (
        (order["created_at"], order["number"]),
        (created, "20260102-030405-1_3-150"),
    ):
        pdf = client.get(
            "/api/bearings/Bearing1_3/work-order.pdf", params={"window": 150, "created_at": moment}
        )
        assert number in pdf.headers["content-disposition"]


def test_metrics_are_exposed(client):
    client.get("/api/fleet")
    assert "bearingsense_requests_total" in client.get("/metrics").text


def test_replay_obeys_commands(client):
    with client.websocket_connect("/api/replay/Bearing1_3?start=10&speed=2000") as socket:
        assert socket.receive_json()["window"] == 10
        socket.send_text(json.dumps({"type": "play"}))
        windows = [socket.receive_json()["window"] for _ in range(12)]
        assert windows == sorted(windows)
        assert windows[-1] > 10
        socket.send_text(json.dumps({"type": "pause"}))
        while socket.receive_json()["playing"]:
            pass
        socket.send_text(json.dumps({"type": "seek", "value": 3}))
        assert socket.receive_json()["window"] == 3
        socket.send_text("nonsense")
        assert socket.receive_json() == {"error": "Unknown command"}


@pytest.mark.parametrize(
    ("path", "headers"),
    [("/api/replay/Bearing9_9", {}), ("/api/replay/Bearing1_3", {"origin": "http://evil.test"})],
)
def test_replay_refuses_unknown_bearings_and_foreign_sites(client, path, headers):
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(path, headers=headers) as s:
        s.receive_json()


def test_empty_service_explains_what_is_missing():
    with TestClient(create_app(Settings(web_dir="absent"), State())) as empty:
        assert empty.get("/api/fleet").json()["bearings"] == []
        assert empty.get("/api/report").status_code == 404
        assert empty.post("/api/predict", json=payload()).status_code == 503


def test_state_is_restored_from_artifacts(tmp_path, state, predictor):
    predictor.save(tmp_path / "model")
    save_asset(tmp_path / "assets", state.assets["Bearing1_3"])
    (tmp_path / "report.json").write_text(json.dumps({"origin": "synthetic"}))
    loaded = load_state(Settings(artifacts_dir=tmp_path))
    assert set(loaded.assets) == {"Bearing1_3"}
    assert loaded.origin == "synthetic"
    recording = generate(SyntheticSpec("Bearing1_3", 160, 0.6, seed=9))
    again = loaded.predictor.timeline(recording, complete=True)
    np.testing.assert_allclose(again.life_s, state.assets["Bearing1_3"].timeline.life_s, rtol=1e-3)


def test_damaged_model_files_are_refused(tmp_path, predictor):
    predictor.save(tmp_path)
    victim = next(tmp_path.glob("*.txt"))
    victim.write_text(victim.read_text() + "\n")
    with pytest.raises(ArtifactError, match="digest"):
        Predictor.load(tmp_path)
    with pytest.raises(ArtifactError, match="No model"):
        Predictor.load(tmp_path / "absent")


def test_console_addresses_open_directly(state, tmp_path):
    (tmp_path / "index.html").write_text("<title>console</title>", encoding="utf-8")
    with TestClient(create_app(Settings(web_dir=tmp_path), state)) as console:
        for page in ("/", "/lab", "/bearings/Bearing1_3"):
            assert "console" in console.get(page).text
        assert console.get("/assets/missing.js").status_code == 404
        assert console.get("/api/unknown").status_code == 404


def test_serve_command_points_at_the_application(monkeypatch):
    started = {}
    monkeypatch.setattr(
        cli.uvicorn, "run", lambda target, **options: started.update(options, target=target)
    )
    cli.serve(port=9000)
    module, name = started["target"].split(":")
    assert callable(getattr(importlib.import_module(module), name))
    assert (started["host"], started["port"]) == ("127.0.0.1", 9000)


def test_web_types_follow_the_api(state):
    committed = json.loads((ROOT / "web" / "openapi.json").read_text(encoding="utf-8"))
    current = create_app(Settings(web_dir="absent"), state).openapi()
    assert committed == json.loads(json.dumps(current)), (
        "Run `bearingsense openapi web/openapi.json`"
    )


def test_published_results_carry_no_waveform(state, tmp_path):
    asset = state.assets["Bearing1_3"]
    save_asset(tmp_path / "assets", publishable(asset))
    settings = Settings(artifacts_dir=tmp_path / "absent", published_dir=tmp_path, web_dir="absent")
    restored = load_state(settings).assets["Bearing1_3"]
    assert restored.signals.low.size == restored.signals.high.size == 0
    assert restored.timeline.life_s == pytest.approx(asset.timeline.life_s, rel=1e-3)
    assert np.abs(restored.signals.spectra - asset.signals.spectra.astype(int)).max() < 8
    client = TestClient(create_app(settings, State(assets={"Bearing1_3": restored})))
    with client.websocket_connect("/api/replay/Bearing1_3") as socket:
        assert socket.receive_json()["low"] == []


def test_own_results_win_over_the_published_ones(tmp_path):
    settings = Settings(artifacts_dir=tmp_path / "own", published_dir=tmp_path / "published")
    assert settings.console_dir == settings.published_dir
    (settings.artifacts_dir / "assets").mkdir(parents=True)
    assert settings.console_dir == settings.artifacts_dir


def test_replay_is_smooth_over_a_real_socket(state):
    with benchmark.Service(state, 8391) as service:
        rate = benchmark.replay_rate(service.url, "Bearing1_3", seconds=1)
    assert rate["updates_per_second"] >= 30


def test_benchmark_request_is_accepted(client):
    assert client.post("/api/predict", json=benchmark.request_body(20)).status_code == 200
