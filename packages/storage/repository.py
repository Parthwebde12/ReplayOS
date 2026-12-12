"""Repository methods for persisting and querying ReplayOS traces and events."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from core import Event, Trace, TraceStatus
from storage.models import EventRow, TraceRow


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _row_to_event(row: EventRow) -> Event:
    return Event.model_validate(
        {
            "schema_version": row.schema_version,
            "event_id": UUID(row.event_id),
            "trace_id": row.trace_id,
            "span_id": row.span_id,
            "parent_span_id": row.parent_span_id,
            "sequence": row.sequence,
            "timestamp": _as_utc(row.timestamp),
            "event_type": row.event_type,
            "payload": row.payload_json,
            "truncated": row.truncated,
            "original_size_bytes": row.original_size_bytes,
            "metadata": row.metadata_json,
        }
    )


def _row_to_trace(row: TraceRow, *, events: list[Event] | None = None) -> Trace:
    return Trace(
        schema_version=row.schema_version,
        trace_id=row.trace_id,
        name=row.name,
        agent_name=row.agent_name,
        started_at=_as_utc(row.started_at),
        ended_at=_as_utc(row.ended_at) if row.ended_at is not None else None,
        status=cast(TraceStatus, row.status),
        metadata=row.metadata_json,
        events=events or [],
    )


class StorageRepository:
    """Data-access layer for ReplayOS traces and events."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def insert_events(self, events: Sequence[Event]) -> tuple[int, int]:
        """Insert events idempotently on event_id.

        Returns (inserted_count, skipped_duplicates).
        """
        if not events:
            return 0, 0

        deduped: dict[str, Event] = {}
        skipped = 0
        for event in events:
            key = str(event.event_id)
            if key in deduped:
                skipped += 1
            else:
                deduped[key] = event

        with self._session_factory() as session:
            existing_ids = set(
                session.scalars(
                    select(EventRow.event_id).where(EventRow.event_id.in_(list(deduped)))
                )
            )
            new_events = [ev for key, ev in deduped.items() if key not in existing_ids]
            skipped += len(existing_ids)
            if not new_events:
                return 0, skipped

            trace_ids = {ev.trace_id for ev in new_events}
            existing_traces = {
                row.trace_id: row
                for row in session.scalars(
                    select(TraceRow).where(TraceRow.trace_id.in_(list(trace_ids)))
                )
            }

            for event in new_events:
                trace_row = existing_traces.get(event.trace_id)
                if trace_row is None:
                    trace_row = TraceRow(
                        trace_id=event.trace_id,
                        schema_version=event.schema_version,
                        started_at=event.timestamp,
                        ended_at=event.timestamp,
                        status="running",
                        metadata_json={},
                    )
                    session.add(trace_row)
                    existing_traces[event.trace_id] = trace_row
                else:
                    if event.timestamp < _as_utc(trace_row.started_at):
                        trace_row.started_at = event.timestamp
                    if trace_row.ended_at is None or event.timestamp > _as_utc(trace_row.ended_at):
                        trace_row.ended_at = event.timestamp

                session.add(
                    EventRow(
                        event_id=str(event.event_id),
                        trace_id=event.trace_id,
                        span_id=event.span_id,
                        parent_span_id=event.parent_span_id,
                        schema_version=event.schema_version,
                        sequence=event.sequence,
                        timestamp=event.timestamp,
                        event_type=event.payload.event_type,
                        payload_json=event.payload.model_dump(mode="json"),
                        truncated=event.truncated,
                        original_size_bytes=event.original_size_bytes,
                        metadata_json=event.metadata,
                    )
                )

            session.commit()
            return len(new_events), skipped

    def upsert_trace(self, trace: Trace) -> None:
        """Create or update trace metadata without touching existing events."""
        with self._session_factory() as session:
            row = session.get(TraceRow, trace.trace_id)
            if row is None:
                row = TraceRow(
                    trace_id=trace.trace_id,
                    schema_version=trace.schema_version,
                    name=trace.name,
                    agent_name=trace.agent_name,
                    started_at=trace.started_at,
                    ended_at=trace.ended_at,
                    status=trace.status,
                    metadata_json=trace.metadata,
                )
                session.add(row)
            else:
                if trace.name is not None:
                    row.name = trace.name
                if trace.agent_name is not None:
                    row.agent_name = trace.agent_name
                if trace.ended_at is not None:
                    row.ended_at = trace.ended_at
                row.status = trace.status
                if trace.metadata:
                    row.metadata_json = {**row.metadata_json, **trace.metadata}
            session.commit()

    def list_traces(self, *, limit: int = 50, offset: int = 0) -> list[Trace]:
        """Return traces ordered newest-first without loading full event bodies."""
        with self._session_factory() as session:
            rows = session.scalars(
                select(TraceRow).order_by(TraceRow.started_at.desc()).limit(limit).offset(offset)
            )
            return [_row_to_trace(row) for row in rows]

    def get_trace(self, trace_id: str) -> Trace | None:
        """Return a trace with its events ordered by sequence, or None if not found."""
        with self._session_factory() as session:
            row = session.get(TraceRow, trace_id)
            if row is None:
                return None
            event_rows = session.scalars(
                select(EventRow)
                .where(EventRow.trace_id == trace_id)
                .order_by(EventRow.sequence.asc(), EventRow.id.asc())
            )
            return _row_to_trace(row, events=[_row_to_event(ev) for ev in event_rows])

    def delete_trace(self, trace_id: str) -> bool:
        """Delete a trace and cascade-delete its events."""
        with self._session_factory() as session:
            row = session.get(TraceRow, trace_id)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    def prune_traces(self, *, older_than_days: int) -> int:
        """Delete traces older than older_than_days and return the count removed."""
        if older_than_days < 0:
            raise ValueError("older_than_days must be >= 0")
        cutoff = datetime.now(UTC) - timedelta(days=older_than_days)
        with self._session_factory() as session:
            rows = list(session.scalars(select(TraceRow).where(TraceRow.started_at < cutoff)))
            for row in rows:
                session.delete(row)
            session.commit()
            return len(rows)
