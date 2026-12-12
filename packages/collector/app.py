"""FastAPI application factory and endpoints for the ReplayOS collector."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from collector.auth import load_or_create_token, verify_bearer_header
from collector.config import CollectorConfig
from compare import AlignOp, CompareResult, compare_traces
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


class ToolCallRecordResponse(BaseModel):
    """Serialized tool call paired with its recorded result."""

    sequence: int
    tool_name: str
    normalized_args: str
    arguments: dict[str, Any]
    output: Any = None
    is_error: bool = False


class AlignedBlockResponse(BaseModel):
    """Serialized aligned region between two tool-call sequences."""

    op: AlignOp
    left: list[ToolCallRecordResponse]
    right: list[ToolCallRecordResponse]


class ToolDiffResponse(BaseModel):
    """Serialized difference between aligned tool calls or diverged blocks."""

    op: AlignOp
    tool_name: str
    left_output: Any = None
    right_output: Any = None
    left_error: bool = False
    right_error: bool = False
    output_changed: bool = False
    error_changed: bool = False


class CompareResultResponse(BaseModel):
    """Serialized comparison result between two traces."""

    left_trace_id: str
    right_trace_id: str
    blocks: list[AlignedBlockResponse]
    diffs: list[ToolDiffResponse]
    has_differences: bool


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

    def _compare_result_to_response(result: CompareResult) -> CompareResultResponse:
        """Convert a dataclass CompareResult to its Pydantic response model."""

        def _record_response(call: Any) -> ToolCallRecordResponse:
            return ToolCallRecordResponse(
                sequence=call.sequence,
                tool_name=call.tool_name,
                normalized_args=call.normalized_args,
                arguments=call.arguments,
                output=call.output,
                is_error=call.is_error,
            )

        blocks = [
            AlignedBlockResponse(
                op=block.op,
                left=[_record_response(c) for c in block.left],
                right=[_record_response(c) for c in block.right],
            )
            for block in result.blocks
        ]
        diffs = [
            ToolDiffResponse(
                op=diff.op,
                tool_name=diff.tool_name,
                left_output=diff.left_output,
                right_output=diff.right_output,
                left_error=diff.left_error,
                right_error=diff.right_error,
                output_changed=diff.output_changed,
                error_changed=diff.error_changed,
            )
            for diff in result.diffs
        ]
        return CompareResultResponse(
            left_trace_id=result.left_trace_id,
            right_trace_id=result.right_trace_id,
            blocks=blocks,
            diffs=diffs,
            has_differences=result.has_differences,
        )

    @app.get("/v1/compare", response_model=CompareResultResponse)
    def compare_traces_endpoint(
        left: str = Query(..., description="Left trace ID"),
        right: str = Query(..., description="Right trace ID"),
        _: None = Depends(_require_auth),
    ) -> CompareResultResponse:
        """Compare two traces by tool-call sequence alignment and output/error diffing."""
        left_trace = repository.get_trace(left)
        if left_trace is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Trace not found: {left}",
            )
        right_trace = repository.get_trace(right)
        if right_trace is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Trace not found: {right}",
            )
        result = compare_traces(left_trace, right_trace)
        return _compare_result_to_response(result)

    return app
