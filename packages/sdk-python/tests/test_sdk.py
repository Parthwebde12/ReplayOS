from collections.abc import Sequence
from pathlib import Path

from fastapi.testclient import TestClient

from collector import CollectorConfig, create_app
from core import Event
from sdk_python import HttpTransport, ReplayClient

FAKE_OPENAI_KEY = "sk-proj-" + ("AbCdEf1234" * 3)


class FakeTransport:
    def __init__(self) -> None:
        self.batches: list[list[Event]] = []
        self.closed = False

    def send_events(self, events: Sequence[Event]) -> None:
        self.batches.append(list(events))

    def close(self) -> None:
        self.closed = True


def test_sdk_records_ordered_redacted_batched_events() -> None:
    transport = FakeTransport()
    with ReplayClient(transport=transport, batch_size=2) as client:
        trace = client.start_trace(trace_id="trace-sdk")
        ev0 = trace.record_model_call("gpt-4o", [{"role": "user", "content": FAKE_OPENAI_KEY}])
        ev1 = trace.record_tool_call("read_file", {"path": "app.py"})
        ev2 = trace.record_tool_result("read_file", output="ok")

    assert [ev0.sequence, ev1.sequence, ev2.sequence] == [0, 1, 2]
    assert len({ev0.event_id, ev1.event_id, ev2.event_id}) == 3
    assert FAKE_OPENAI_KEY not in ev0.model_dump_json()
    assert len(transport.batches) == 2
    assert [len(b) for b in transport.batches] == [2, 1]
    assert transport.closed is True


def test_sdk_http_transport_against_inprocess_collector(tmp_path: Path) -> None:
    cfg = CollectorConfig(
        database_url=f"sqlite:///{(tmp_path / 'sdk.db').as_posix()}",
        token_path=tmp_path / "token",
    )
    app = create_app(cfg)
    with TestClient(app, base_url="http://127.0.0.1:8742") as test_client:
        token = str(app.state.token)
        test_client.headers.update({"Authorization": f"Bearer {token}"})
        transport = HttpTransport(client=test_client)
        with ReplayClient(transport=transport, batch_size=10) as client:
            trace = client.start_trace(trace_id="trace-http")
            trace.record_tool_call("ls", {"path": "."})
            trace.record_model_response("gpt-4o", content="done", usage={"prompt_tokens": 5})

        res = test_client.get("/v1/traces/trace-http")
        assert res.status_code == 200
        assert [e["sequence"] for e in res.json()["events"]] == [0, 1]


def test_sdk_unreachable_collector_does_not_crash_agent() -> None:
    transport = HttpTransport(base_url="http://127.0.0.1:1", token="unused", timeout=0.1)
    with ReplayClient(transport=transport, batch_size=1) as client:
        trace = client.start_trace()
        trace.record_error("RuntimeError", "simulated")
