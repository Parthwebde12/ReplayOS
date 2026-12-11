"""Python SDK client and trace recorder for ReplayOS."""

from __future__ import annotations

from datetime import UTC, datetime
from types import TracebackType
from typing import Any
from uuid import uuid4

from core import (
    ErrorPayload,
    Event,
    EventPayload,
    ModelCallPayload,
    ModelResponsePayload,
    RedactionEngine,
    ToolCallPayload,
    ToolResultPayload,
    redact_event,
)
from sdk_python.transport import HttpTransport, Transport


class TraceRecorder:
    """Records ordered events for a single trace execution."""

    def __init__(self, client: ReplayClient, trace_id: str) -> None:
        self._client = client
        self.trace_id = trace_id
        self._sequence = 0

    def _next_sequence(self) -> int:
        seq = self._sequence
        self._sequence += 1
        return seq

    def record(
        self,
        payload: EventPayload,
        *,
        span_id: str | None = None,
        parent_span_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Event:
        """Create, redact, and enqueue an event for this trace."""
        event = Event(
            event_id=uuid4(),
            trace_id=self.trace_id,
            span_id=span_id or str(uuid4()),
            parent_span_id=parent_span_id,
            sequence=self._next_sequence(),
            timestamp=datetime.now(UTC),
            payload=payload,
            metadata=metadata or {},
        )
        return self._client._enqueue(event)

    def record_model_call(
        self,
        model: str,
        messages: list[dict[str, Any]],
        *,
        parameters: dict[str, Any] | None = None,
        span_id: str | None = None,
        parent_span_id: str | None = None,
    ) -> Event:
        return self.record(
            ModelCallPayload(model=model, messages=messages, parameters=parameters or {}),
            span_id=span_id,
            parent_span_id=parent_span_id,
        )

    def record_model_response(
        self,
        model: str,
        content: Any = None,
        *,
        tool_calls: list[dict[str, Any]] | None = None,
        usage: dict[str, int] | None = None,
        finish_reason: str | None = None,
        latency_ms: float | None = None,
        span_id: str | None = None,
        parent_span_id: str | None = None,
    ) -> Event:
        return self.record(
            ModelResponsePayload(
                model=model,
                content=content,
                tool_calls=tool_calls or [],
                usage=usage or {},
                finish_reason=finish_reason,
                latency_ms=latency_ms,
            ),
            span_id=span_id,
            parent_span_id=parent_span_id,
        )

    def record_tool_call(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        *,
        span_id: str | None = None,
        parent_span_id: str | None = None,
    ) -> Event:
        return self.record(
            ToolCallPayload(tool_name=tool_name, arguments=arguments or {}),
            span_id=span_id,
            parent_span_id=parent_span_id,
        )

    def record_tool_result(
        self,
        tool_name: str,
        output: Any = None,
        *,
        is_error: bool = False,
        duration_ms: float | None = None,
        span_id: str | None = None,
        parent_span_id: str | None = None,
    ) -> Event:
        return self.record(
            ToolResultPayload(
                tool_name=tool_name,
                output=output,
                is_error=is_error,
                duration_ms=duration_ms,
            ),
            span_id=span_id,
            parent_span_id=parent_span_id,
        )

    def record_error(
        self,
        error_type: str,
        message: str,
        *,
        traceback: str | None = None,
        details: dict[str, Any] | None = None,
        span_id: str | None = None,
        parent_span_id: str | None = None,
    ) -> Event:
        return self.record(
            ErrorPayload(
                error_type=error_type,
                message=message,
                traceback=traceback,
                details=details or {},
            ),
            span_id=span_id,
            parent_span_id=parent_span_id,
        )


class ReplayClient:
    """Client for recording and batching agent execution events to ReplayOS."""

    def __init__(
        self,
        transport: Transport | None = None,
        *,
        base_url: str = "http://127.0.0.1:8742",
        token: str | None = None,
        batch_size: int = 20,
        redaction_engine: RedactionEngine | None = None,
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1")
        self._transport: Transport = transport or HttpTransport(base_url=base_url, token=token)
        self._batch_size = batch_size
        self._redaction_engine = redaction_engine or RedactionEngine()
        self._buffer: list[Event] = []

    def start_trace(self, trace_id: str | None = None) -> TraceRecorder:
        """Start recording a new trace."""
        return TraceRecorder(self, trace_id or str(uuid4()))

    def _enqueue(self, event: Event) -> Event:
        redacted = redact_event(event, engine=self._redaction_engine)
        self._buffer.append(redacted)
        if len(self._buffer) >= self._batch_size:
            self.flush()
        return redacted

    def flush(self) -> None:
        """Flush buffered events to the configured transport."""
        if not self._buffer:
            return
        batch = self._buffer
        self._buffer = []
        self._transport.send_events(batch)

    def close(self) -> None:
        """Flush remaining events and close the transport."""
        self.flush()
        self._transport.close()

    def __enter__(self) -> ReplayClient:
        return self

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc_val: BaseException | None,
        _exc_tb: TracebackType | None,
    ) -> None:
        self.close()
