"""FastAPI application factory and endpoints for the ReplayOS collector."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from collector.auth import load_or_create_token, verify_bearer_header
from collector.config import CollectorConfig
from core import Event, RedactionEngine, Trace, enforce_event_size_limit, redact_event
from storage import StorageRepository, create_db_engine, create_session_factory, init_db


class EventBatchRequest(BaseModel):
    """Batch wrapper accepted by POST /v1/events."""

    events: list[Event]


class IngestResponse(BaseModel):
    """Result summary returned by POST /v1/events."""

    inserted: int
    skipped: int


class DeleteTraceResponse(BaseModel):
    """Confirmation returned by DELETE /v1/traces/{trace_id}."""

    deleted: bool
    trace_id: str


def _extract_hostname(host_header: str) -> str:
    value = host_header.strip().lower()
    if value.startswith("["):
        end = value.find("]")
        return value[1:end] if end != -1 else value
    return value.split(":", 1)[0]


def create_app(config: CollectorConfig | None = None) -> FastAPI:
    """Create a configured ReplayOS collector FastAPI app."""
    cfg = config or CollectorConfig()
    token = cfg.token or load_or_create_token(cfg.token_path)
    engine = create_db_engine(cfg.database_url)
    init_db(engine)
    repository = StorageRepository(create_session_factory(engine))
    redaction_engine = (
        RedactionEngine.from_custom_patterns(cfg.custom_redaction_patterns)
        if cfg.custom_redaction_patterns
        else RedactionEngine()
    )
    allowed_hosts = {host.lower() for host in cfg.allowed_hosts}

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="ReplayOS Collector", version="0.1.0", lifespan=_lifespan)
    app.state.config = cfg
    app.state.token = token
    app.state.engine = engine
    app.state.repository = repository

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def _validate_host(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        hostname = _extract_hostname(request.headers.get("host", ""))
        if not hostname or hostname not in allowed_hosts:
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Invalid Host header"},
            )
        return await call_next(request)

    def _require_auth(authorization: str | None = Header(default=None)) -> None:
        verify_bearer_header(authorization, token)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/events", response_model=IngestResponse)
    def ingest_events(
        body: Event | EventBatchRequest | list[Event],
        _: None = Depends(_require_auth),
    ) -> IngestResponse:
        if isinstance(body, Event):
            raw_events = [body]
        elif isinstance(body, EventBatchRequest):
            raw_events = body.events
        else:
            raw_events = body

        processed = [
            enforce_event_size_limit(
                redact_event(event, engine=redaction_engine),
                max_bytes=cfg.max_event_bytes,
            )
            for event in raw_events
        ]
        inserted, skipped = repository.insert_events(processed)
        return IngestResponse(inserted=inserted, skipped=skipped)

    @app.get("/v1/traces", response_model=list[Trace])
    def list_traces(
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        _: None = Depends(_require_auth),
    ) -> list[Trace]:
        return repository.list_traces(limit=limit, offset=offset)

    @app.get("/v1/traces/{trace_id}", response_model=Trace)
    def get_trace(trace_id: str, _: None = Depends(_require_auth)) -> Trace:
        trace = repository.get_trace(trace_id)
        if trace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trace not found")
        return trace

    @app.delete("/v1/traces/{trace_id}", response_model=DeleteTraceResponse)
    def delete_trace(trace_id: str, _: None = Depends(_require_auth)) -> DeleteTraceResponse:
        if not repository.delete_trace(trace_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trace not found")
        return DeleteTraceResponse(deleted=True, trace_id=trace_id)

    return app
