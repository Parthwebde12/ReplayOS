"""Tests for the read-only ReplayOS MCP server."""

from __future__ import annotations

import io
import json
import uuid
from datetime import UTC, datetime, timedelta

from core import (
    Event,
    ToolCallPayload,
    ToolResultPayload,
    Trace,
)
from mcp_server import UNTRUSTED_NOTICE, create_server
from storage import StorageRepository, create_db_engine, create_session_factory, init_db


def _make_repo() -> StorageRepository:
    engine = create_db_engine("sqlite:///:memory:")
    init_db(engine)
    return StorageRepository(create_session_factory(engine))


def _seed_trace(repo: StorageRepository, trace_id: str, tool_name: str = "read_file") -> Trace:
    now = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    events = [
        Event(
            event_id=str(uuid.uuid4()),
            trace_id=trace_id,
            span_id="span-1",
            sequence=1,
            timestamp=now,
            event_type="tool_call",
            payload=ToolCallPayload(tool_name=tool_name, arguments={"path": "a.py"}),
        ),
        Event(
            event_id=str(uuid.uuid4()),
            trace_id=trace_id,
            span_id="span-1",
            sequence=2,
            timestamp=now + timedelta(seconds=1),
            event_type="tool_result",
            payload=ToolResultPayload(tool_name=tool_name, output="ok", is_error=False),
        ),
    ]
    trace = Trace(
        trace_id=trace_id,
        agent_name="test-agent",
        status="completed",
        started_at=now,
        ended_at=now + timedelta(seconds=2),
        events=events,
    )
    repo.upsert_trace(trace)
    return trace


def test_mcp_initialize_and_tools_list() -> None:
    repo = _make_repo()
    server = create_server(repo)

    init_resp = server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp is not None
    assert init_resp["result"]["capabilities"] == {"tools": {}}

    list_resp = server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp is not None
    names = {t["name"] for t in list_resp["result"]["tools"]}
    assert names == {"list_traces", "get_trace", "get_trace_summary", "compare_traces"}


def test_mcp_read_only_tools_wrap_untrusted_data() -> None:
    repo = _make_repo()
    _seed_trace(repo, "trace-1", tool_name="read_file")
    _seed_trace(repo, "trace-2", tool_name="write_file")
    server = create_server(repo)

    for tool_name, args in [
        ("list_traces", {"limit": 10, "offset": 0}),
        ("get_trace", {"trace_id": "trace-1"}),
        ("get_trace_summary", {"trace_id": "trace-1"}),
        ("compare_traces", {"trace_id_a": "trace-1", "trace_id_b": "trace-2"}),
    ]:
        resp = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": args},
            }
        )
        assert resp is not None
        assert resp["result"]["isError"] is False
        payload = json.loads(resp["result"]["content"][0]["text"])
        assert payload["untrusted_data"] is True
        assert payload["notice"] == UNTRUSTED_NOTICE


def test_mcp_stdio_roundtrip_and_errors() -> None:
    repo = _make_repo()
    server = create_server(repo)
    stdin = io.StringIO(
        "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "notifications/initialized"}),
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {"name": "get_trace", "arguments": {"trace_id": "missing"}},
                    }
                ),
                json.dumps({"jsonrpc": "2.0", "id": 3, "method": "unknown/method"}),
            ]
        )
        + "\n"
    )
    stdout = io.StringIO()
    server.serve_stdio(stdin=stdin, stdout=stdout)

    lines = [json.loads(line) for line in stdout.getvalue().strip().splitlines()]
    assert len(lines) == 2
    assert lines[0]["id"] == 2
    assert lines[0]["error"]["code"] == -32602
    assert lines[1]["id"] == 3
    assert lines[1]["error"]["code"] == -32601
