import os
import stat
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from collector import CollectorConfig, create_app, load_or_create_token
from core import CURRENT_SCHEMA_VERSION

FAKE_OPENAI_KEY = "sk-proj-" + ("AbCdEf1234" * 3)


def _make_client(tmp_path: Path, *, max_event_bytes: int = 1024 * 1024) -> tuple[TestClient, str]:
    cfg = CollectorConfig(
        database_url=f"sqlite:///{(tmp_path / 'collector.db').as_posix()}",
        token_path=tmp_path / "token",
        max_event_bytes=max_event_bytes,
    )
    app = create_app(cfg)
    client = TestClient(app, base_url="http://127.0.0.1:8742")
    return client, str(app.state.token)


def _sample_event(
    *,
    event_id: str | None = None,
    trace_id: str = "trace-1",
    sequence: int = 0,
    output: str = "ok",
    schema_version: int = CURRENT_SCHEMA_VERSION,
) -> dict[str, object]:
    return {
        "schema_version": schema_version,
        "event_id": event_id or str(uuid4()),
        "trace_id": trace_id,
        "span_id": "span-1",
        "sequence": sequence,
        "timestamp": datetime(2026, 12, 11, 10, 0, tzinfo=UTC).isoformat(),
        "payload": {
            "event_type": "tool_result",
            "tool_name": "read_file",
            "output": output,
        },
    }


def test_token_generated_and_reused(tmp_path: Path) -> None:
    token_path = tmp_path / "nested" / "token"
    first = load_or_create_token(token_path)
    second = load_or_create_token(token_path)
    assert first == second
    assert len(first) >= 32
    if os.name != "nt":
        assert stat.S_IMODE(token_path.stat().st_mode) == 0o600


def test_health_and_bearer_auth(tmp_path: Path) -> None:
    client, token = _make_client(tmp_path)
    with client:
        assert client.get("/health").status_code == 200
        assert client.get("/v1/traces").status_code == 401
        assert (
            client.get("/v1/traces", headers={"Authorization": "Bearer wrong"}).status_code == 401
        )
        ok = client.get("/v1/traces", headers={"Authorization": f"Bearer {token}"})
        assert ok.status_code == 200
        assert ok.json() == []


def test_host_validation_and_cors_allowlist(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    with client:
        bad_host = client.get("/health", headers={"Host": "evil.example.com"})
        assert bad_host.status_code == 403

        allowed_cors = client.options(
            "/v1/traces",
            headers={
                "Origin": "http://127.0.0.1:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert allowed_cors.headers.get("access-control-allow-origin") == "http://127.0.0.1:3000"

        blocked_cors = client.options(
            "/v1/traces",
            headers={
                "Origin": "https://evil.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert "access-control-allow-origin" not in blocked_cors.headers


def test_ingest_redaction_truncation_idempotency_and_crud(tmp_path: Path) -> None:
    client, token = _make_client(tmp_path, max_event_bytes=1024)
    headers = {"Authorization": f"Bearer {token}"}
    with client:
        # Reject unknown newer schema_version.
        bad_version = _sample_event(schema_version=CURRENT_SCHEMA_VERSION + 1)
        assert client.post("/v1/events", json=bad_version, headers=headers).status_code == 422

        # Single event with secret + duplicate replay.
        ev0_id = str(uuid4())
        ev0 = _sample_event(event_id=ev0_id, sequence=0, output=f"key={FAKE_OPENAI_KEY}")
        res1 = client.post("/v1/events", json=ev0, headers=headers)
        assert res1.status_code == 200
        assert res1.json() == {"inserted": 1, "skipped": 0}

        res_dup = client.post("/v1/events", json=ev0, headers=headers)
        assert res_dup.status_code == 200
        assert res_dup.json() == {"inserted": 0, "skipped": 1}

        # Batch with oversized payload to verify truncation.
        ev1 = _sample_event(sequence=1, output="z" * 4000)
        res_batch = client.post("/v1/events", json={"events": [ev1]}, headers=headers)
        assert res_batch.status_code == 200
        assert res_batch.json() == {"inserted": 1, "skipped": 0}

        # Read list & ordered detail.
        listed = client.get("/v1/traces", headers=headers)
        assert listed.status_code == 200
        assert [t["trace_id"] for t in listed.json()] == ["trace-1"]

        detail = client.get("/v1/traces/trace-1", headers=headers)
        assert detail.status_code == 200
        events = detail.json()["events"]
        assert [e["sequence"] for e in events] == [0, 1]
        assert events[0]["payload"]["output"] == "key=[REDACTED:openai_key]"
        assert FAKE_OPENAI_KEY not in detail.text
        assert events[1]["truncated"] is True
        assert events[1]["original_size_bytes"] > 1024

        # Delete and verify 404 afterwards.
        deleted = client.delete("/v1/traces/trace-1", headers=headers)
        assert deleted.status_code == 200
        assert deleted.json() == {"deleted": True, "trace_id": "trace-1"}
        assert client.get("/v1/traces/trace-1", headers=headers).status_code == 404
        assert client.delete("/v1/traces/trace-1", headers=headers).status_code == 404
