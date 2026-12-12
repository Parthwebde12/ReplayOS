from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select

from core import Event, ToolCallPayload, ToolResultPayload
from storage import (
    EventRow,
    StorageRepository,
    create_db_engine,
    create_session_factory,
    init_db,
)


def _repo_for_tmp(tmp_path: Path) -> tuple[StorageRepository, str]:
    db_url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    engine = create_db_engine(db_url)
    init_db(engine)
    return StorageRepository(create_session_factory(engine)), db_url


def test_alembic_upgrade_head_creates_tables_and_indexes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_url = f"sqlite:///{(tmp_path / 'migrated.db').as_posix()}"
    monkeypatch.setenv("REPLAYOS_DATABASE_URL", db_url)

    repo_root = Path(__file__).resolve().parents[3]
    cfg = Config(str(repo_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(repo_root / "packages" / "storage" / "alembic"))
    command.upgrade(cfg, "head")

    engine = create_db_engine(db_url)
    inspector = inspect(engine)
    assert set(inspector.get_table_names()) >= {"traces", "events", "alembic_version"}
    index_names = {idx["name"] for idx in inspector.get_indexes("events")}
    assert "ix_events_trace_id_sequence" in index_names
    engine.dispose()


def test_idempotent_event_insert(tmp_path: Path) -> None:
    repo, _ = _repo_for_tmp(tmp_path)
    shared_id = uuid4()
    ts = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    ev1 = Event(
        event_id=shared_id,
        trace_id="trace-idem",
        span_id="span-1",
        sequence=0,
        timestamp=ts,
        payload=ToolCallPayload(tool_name="ls", arguments={}),
    )
    ev2 = Event(
        event_id=uuid4(),
        trace_id="trace-idem",
        span_id="span-1",
        sequence=1,
        timestamp=ts + timedelta(seconds=1),
        payload=ToolResultPayload(tool_name="ls", output="ok"),
    )

    inserted, skipped = repo.insert_events([ev1, ev1, ev2])
    assert (inserted, skipped) == (2, 1)

    inserted_again, skipped_again = repo.insert_events([ev1, ev2])
    assert (inserted_again, skipped_again) == (0, 2)


def test_trace_ordering_listing_and_cascade_delete(tmp_path: Path) -> None:
    repo, db_url = _repo_for_tmp(tmp_path)
    t0 = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)
    t1 = t0 + timedelta(minutes=5)

    repo.insert_events(
        [
            Event(
                trace_id="trace-old",
                span_id="s1",
                sequence=2,
                timestamp=t0 + timedelta(seconds=2),
                payload=ToolResultPayload(tool_name="read", output="done"),
            ),
            Event(
                trace_id="trace-old",
                span_id="s1",
                sequence=0,
                timestamp=t0,
                payload=ToolCallPayload(tool_name="read", arguments={"path": "a.py"}),
            ),
            Event(
                trace_id="trace-new",
                span_id="s2",
                sequence=0,
                timestamp=t1,
                payload=ToolCallPayload(tool_name="ls", arguments={}),
            ),
        ]
    )

    traces = repo.list_traces()
    assert [t.trace_id for t in traces] == ["trace-new", "trace-old"]

    loaded = repo.get_trace("trace-old")
    assert loaded is not None
    assert [ev.sequence for ev in loaded.events] == [0, 2]

    assert repo.delete_trace("trace-old") is True
    assert repo.delete_trace("trace-old") is False
    assert repo.get_trace("trace-old") is None

    engine = create_db_engine(db_url)
    session_factory = create_session_factory(engine)
    with session_factory() as session:
        remaining = list(session.scalars(select(EventRow)))
        assert [row.trace_id for row in remaining] == ["trace-new"]
    engine.dispose()


def test_prune_traces_deletes_old_runs(tmp_path: Path) -> None:
    repo, _ = _repo_for_tmp(tmp_path)
    now = datetime.now(UTC)
    repo.insert_events(
        [
            Event(
                trace_id="old-trace",
                span_id="s1",
                sequence=0,
                timestamp=now - timedelta(days=10),
                payload=ToolCallPayload(tool_name="ls", arguments={}),
            ),
            Event(
                trace_id="fresh-trace",
                span_id="s2",
                sequence=0,
                timestamp=now - timedelta(days=1),
                payload=ToolCallPayload(tool_name="ls", arguments={}),
            ),
        ]
    )
    assert repo.prune_traces(older_than_days=5) == 1
    assert [t.trace_id for t in repo.list_traces()] == ["fresh-trace"]
