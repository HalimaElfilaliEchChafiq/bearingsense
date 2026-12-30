"""HTTP and WebSocket API."""

from __future__ import annotations

import base64
import binascii
import json
import re
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from http import HTTPStatus
from pathlib import Path
from typing import Annotated, Any, Final

import httpx
import numpy as np
import structlog
from fastapi import FastAPI, HTTPException, Query, Request, Response, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import AwareDatetime, BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Scope

from bearingsense.config import Settings, get_settings
from bearingsense.copilot.assistant import DEFAULT_QUESTION, Answer, Assistant, OpenAICompatible
from bearingsense.copilot.retrieval import NoteIndex, load_notes
from bearingsense.copilot.work_order import WorkOrder, draft, to_pdf
from bearingsense.data.catalog import CONDITIONS, WINDOW_SAMPLES
from bearingsense.data.quality import check_and_repair
from bearingsense.data.recording import Recording, RecordingError
from bearingsense.labels.targets import Stage
from bearingsense.serving.limits import BodyLimit, OneAtATime
from bearingsense.serving.predictor import Predictor
from bearingsense.serving.replay import MAX_SPEED, stream
from bearingsense.serving.store import Asset, load_assets
from bearingsense.serving.timeline import Driver, Event, Timeline, facts_at

log = structlog.get_logger(__name__)

MAX_WINDOWS: Final = 2880  # eight hours
MAX_BODY_BYTES: Final = 80 * 1024 * 1024
PREDICT_WAIT_S: Final = 30.0
SPARK_POINTS: Final = 60
REQUESTS = Counter("bearingsense_requests_total", "Requests", ["path", "status"])
LATENCY = Histogram("bearingsense_request_seconds", "Request latency", ["path"])


@dataclass
class State:
    """What the service holds in memory."""

    assets: dict[str, Asset] = field(default_factory=dict)
    report: dict[str, Any] = field(default_factory=dict)
    predictor: Predictor | None = None
    assistant: Assistant = field(default_factory=lambda: Assistant(NoteIndex(load_notes())))
    origin: str = "unknown"


class FleetRow(BaseModel):
    """Status of one bearing at its current moment."""

    bearing_id: str
    condition_id: int
    speed_rpm: float
    load_n: float
    now: int
    length: int
    stage: Stage
    life_s: float
    low_s: float
    high_s: float
    level_ratio: float
    trend: list[float]
    last_event: Event | None
    drivers: list[Driver]


class Fleet(BaseModel):
    """All bearings and where their data comes from."""

    origin: str
    bearings: list[FleetRow]


class AssetDetail(BaseModel):
    """History of one bearing and its display spectrogram."""

    now: int
    timeline: Timeline
    spectra_bands: int
    spectra_base64: str


class PredictRequest(BaseModel):
    """Snapshots of one bearing, oldest first, from the start of its life."""

    condition_id: int = Field(ge=1, le=3)
    horizontal_base64: str = Field(description="Little-endian float32, 2560 samples per window, g")
    vertical_base64: str = Field(description="Same layout as the horizontal axis")


class PredictResponse(BaseModel):
    """Estimate at the last snapshot."""

    windows: int = Field(description="Snapshots used, without unusable ones at the start")
    stage: Stage
    life_s: float
    low_s: float
    high_s: float
    wear_detected: bool
    drivers: list[Driver]
    model: str


class ExplainRequest(BaseModel):
    """Question about one moment."""

    window: int = Field(ge=0)
    question: str = Field(default=DEFAULT_QUESTION, max_length=500)


class WorkOrderRequest(BaseModel):
    """Moment for which to draft a work order."""

    window: int = Field(ge=0)


class Health(BaseModel):
    """Readiness of the service."""

    status: str
    bearings: int
    model: str | None
    language_model: bool


class Console(StaticFiles):
    """Built console; its page addresses all answer with the same document."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        """Serve a file, or the console itself for one of its page addresses."""
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as error:
            page = not Path(path).suffix and not path.startswith("api")
            if error.status_code != HTTPStatus.NOT_FOUND or not page:
                raise
            return await super().get_response("index.html", scope)


def _decode(encoded: str, name: str) -> np.ndarray[tuple[int, ...], np.dtype[np.float32]]:
    try:
        values = np.frombuffer(base64.b64decode(encoded, validate=True), dtype="<f4")
    except (binascii.Error, ValueError) as error:
        raise HTTPException(422, f"{name} is not base64 float32 data") from error
    if values.size == 0 or values.size % WINDOW_SAMPLES:
        raise HTTPException(422, f"{name} must hold whole windows of {WINDOW_SAMPLES} samples")
    if values.size // WINDOW_SAMPLES > MAX_WINDOWS:
        raise HTTPException(413, f"At most {MAX_WINDOWS} windows per request")
    if not np.isfinite(values).all():
        raise HTTPException(422, f"{name} contains missing values")
    return values.reshape(-1, WINDOW_SAMPLES)


def load_state(settings: Settings) -> State:
    """Load assets, report and model from the artifacts folder."""
    folder = settings.console_dir
    report_path = folder / "report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    model_dir = folder / "model"
    predictor = Predictor.load(model_dir) if (model_dir / "model.json").exists() else None
    chat = None
    embedder = None
    if settings.llm_base_url and settings.llm_model:
        chat = OpenAICompatible(
            settings.llm_base_url, settings.llm_model, settings.llm_api_key, settings.llm_timeout_s
        )
        if settings.embedding_model:
            client, name = chat, settings.embedding_model
            embedder = lambda texts: client.embed(name, texts)  # noqa: E731 - short closure
    notes = load_notes()
    try:
        index = NoteIndex(notes, embedder)
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
        log.warning("embeddings_unavailable", error=type(error).__name__)
        index = NoteIndex(notes)
    return State(
        assets=load_assets(folder / "assets") if (folder / "assets").exists() else {},
        report=report,
        predictor=predictor,
        assistant=Assistant(index, chat),
        origin=str(report.get("origin", "unknown")),
    )


def reliability_of(report: dict[str, Any]) -> str:
    """Say how often the band held the truth on the test bearings, when that was measured."""
    coverage = (report.get("test") or {}).get("coverage")
    if not coverage:
        return ""
    return (
        f"On the test bearings, the band held the true remaining life {coverage['measured']:.0%} "
        f"of the time, for {coverage['nominal']:.0%} intended."
    ).replace("%", " %")


def _spark(timeline: Timeline, now: int) -> list[float]:
    seen = np.asarray(timeline.level_ratio[: now + 1])
    index = np.unique(np.linspace(0, now, min(SPARK_POINTS, now + 1)).astype(int))
    return [round(float(v), 3) for v in seen[index]]


def fleet_row(asset: Asset) -> FleetRow:
    """Summarise an asset at its current moment, using nothing later."""
    line, now = asset.timeline, asset.now
    events = line.events_until(now)
    return FleetRow(
        bearing_id=line.bearing_id,
        condition_id=line.condition_id,
        speed_rpm=line.speed_rpm,
        load_n=line.load_n,
        now=now,
        length=line.length,
        stage=line.stage[now],
        life_s=line.life_s[now],
        low_s=line.low_s[now],
        high_s=line.high_s[now],
        level_ratio=line.level_ratio[now],
        trend=_spark(line, now),
        last_event=events[-1] if events else None,
        drivers=line.drivers_at(now),
    )


def create_app(settings: Settings | None = None, state: State | None = None) -> FastAPI:  # noqa: PLR0915 - routes are declared together
    """Build the application; tests pass their own state."""
    config = settings or get_settings()
    holder = state or State()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if state is None:
            loaded = load_state(config)
            holder.__dict__.update(loaded.__dict__)
            log.info("service_ready", bearings=len(holder.assets), origin=holder.origin)
        yield

    app = FastAPI(title="BearingSense API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["content-type"],
    )

    # The largest prediction needs about 600 MB, so only one runs at a time.
    app.add_middleware(OneAtATime, path="/api/predict", wait_s=PREDICT_WAIT_S)
    app.add_middleware(BodyLimit, max_bytes=MAX_BODY_BYTES)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        """Explain what is wrong without sending the input back."""
        fields = ("type", "loc", "msg")
        detail = [{key: item[key] for key in fields} for item in error.errors()]
        return JSONResponse({"detail": detail}, HTTPStatus.UNPROCESSABLE_ENTITY)

    @app.middleware("http")
    async def observe(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        started = time.perf_counter()
        status = int(HTTPStatus.INTERNAL_SERVER_ERROR)
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            route = getattr(request.scope.get("route"), "path", "static")
            LATENCY.labels(route).observe(time.perf_counter() - started)
            REQUESTS.labels(route, str(status)).inc()
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    def asset_or_404(bearing_id: str) -> Asset:
        asset = holder.assets.get(bearing_id)
        if asset is None:
            raise HTTPException(404, "Unknown bearing")
        return asset

    def moment(bearing_id: str, window: int) -> tuple[Asset, int]:
        asset = asset_or_404(bearing_id)
        if window >= asset.timeline.length:
            raise HTTPException(422, "The recording is shorter than this window")
        return asset, window

    def order_for(bearing_id: str, window: int, created: datetime | None = None) -> WorkOrder:
        asset, at = moment(bearing_id, window)
        facts = facts_at(asset.timeline, at)
        notes = holder.assistant.notes_for(facts, "replacement steps and lubrication")
        return draft(facts, notes, at, created, reliability_of(holder.report))

    @app.get("/api/health")
    def health() -> Health:
        """Report readiness."""
        return Health(
            status="ok",
            bearings=len(holder.assets),
            model=holder.predictor.name if holder.predictor else None,
            language_model=holder.assistant.model is not None,
        )

    @app.get("/api/fleet")
    def fleet() -> Fleet:
        """List every bearing at its current moment, most urgent first."""
        urgency = {"critical": 0, "degrading": 1, "healthy": 2}
        rows = [fleet_row(asset) for asset in holder.assets.values()]
        rows.sort(key=lambda row: (urgency[row.stage], row.low_s))
        return Fleet(origin=holder.origin, bearings=rows)

    @app.get("/api/bearings/{bearing_id}")
    def bearing(bearing_id: str) -> AssetDetail:
        """Return the history of one bearing."""
        asset = asset_or_404(bearing_id)
        spectra = asset.signals.spectra
        return AssetDetail(
            now=asset.now,
            timeline=asset.timeline,
            spectra_bands=spectra.shape[1],
            spectra_base64=base64.b64encode(spectra.tobytes()).decode(),
        )

    @app.get("/api/report")
    def report() -> dict[str, Any]:
        """Return the evaluation report shown in the model lab."""
        if not holder.report:
            raise HTTPException(404, "No evaluation report. Run `bearingsense evaluate` first.")
        return holder.report

    @app.post("/api/predict")
    def predict(request: PredictRequest) -> PredictResponse:
        """Estimate the remaining life from raw snapshots."""
        if holder.predictor is None:
            raise HTTPException(503, "No trained model is installed")
        horizontal = _decode(request.horizontal_base64, "horizontal_base64")
        vertical = _decode(request.vertical_base64, "vertical_base64")
        if horizontal.shape != vertical.shape:
            raise HTTPException(422, "Both axes need the same number of windows")
        condition = CONDITIONS[request.condition_id]
        unknown = np.full(len(horizontal), np.nan, dtype=np.float32)
        recording = Recording(f"Bearing{condition.id}_0", horizontal, vertical, unknown)
        try:
            recording, _ = check_and_repair(recording)
        except RecordingError as error:
            raise HTTPException(422, str(error)) from error
        line = holder.predictor.timeline(recording, last_only=True)
        return PredictResponse(
            windows=recording.n_windows,
            stage=line.stage[-1],
            life_s=line.life_s[-1],
            low_s=line.low_s[-1],
            high_s=line.high_s[-1],
            wear_detected=line.onset is not None,
            drivers=line.drivers[-1],
            model=holder.predictor.name,
        )

    @app.post("/api/bearings/{bearing_id}/explain")
    def explain(bearing_id: str, request: ExplainRequest) -> Answer:
        """Explain the situation at one moment."""
        asset, at = moment(bearing_id, request.window)
        return holder.assistant.answer(facts_at(asset.timeline, at), request.question)

    @app.post("/api/bearings/{bearing_id}/work-order")
    def work_order(bearing_id: str, request: WorkOrderRequest) -> WorkOrder:
        """Draft a work order."""
        return order_for(bearing_id, request.window)

    @app.get("/api/bearings/{bearing_id}/work-order.pdf")
    def work_order_pdf(
        bearing_id: str,
        window: Annotated[int, Query(ge=0)],
        created_at: Annotated[
            AwareDatetime | None, Query(description="Time of the draft, to keep its number")
        ] = None,
    ) -> Response:
        """Return the work order as a printable PDF."""
        order = order_for(bearing_id, window, created_at)
        safe = re.sub(r"[^A-Za-z0-9_-]", "", order.number)
        return Response(
            to_pdf(order),
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="{safe}.pdf"'},
        )

    @app.websocket("/api/replay/{bearing_id}")
    async def replay(
        socket: WebSocket,
        bearing_id: str,
        start: Annotated[int, Query(ge=0)] = 0,
        speed: Annotated[float, Query(ge=1, le=MAX_SPEED)] = 600,
    ) -> None:
        """Stream a life in accelerated time."""
        origin = socket.headers.get("origin")
        host = socket.headers.get("host", "")
        same_site = origin is not None and origin.split("://")[-1] == host
        asset = holder.assets.get(bearing_id)
        if asset is None or (origin and not same_site and origin not in config.allowed_origins):
            await socket.close(code=1008)
            return
        await stream(socket, asset, start, speed)

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        """Prometheus metrics."""
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    web = Path(config.web_dir)
    if web.is_dir():
        app.mount("/", Console(directory=web, html=True), name="web")
    return app
