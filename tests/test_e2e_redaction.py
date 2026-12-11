from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cli.main import main as cli_main
from collector import CollectorConfig, create_app
from sdk_python import HttpTransport, ReplayClient

FAKE_GITHUB_TOKEN = "ghp_" + ("a1B2c3D4e5" * 4)


def test_e2e_simulated_agent_run_redacted_end_to_end(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_url = f"sqlite:///{(tmp_path / 'e2e.db').as_posix()}"
    app = create_app(CollectorConfig(database_url=db_url, token_path=tmp_path / "token"))

    with TestClient(app, base_url="http://127.0.0.1:8742") as test_client:
        test_client.headers.update({"Authorization": f"Bearer {app.state.token}"})
        with ReplayClient(transport=HttpTransport(client=test_client), batch_size=2) as client:
            trace = client.start_trace(trace_id="trace-e2e")
            trace.record_model_call(
                "fake-model",
                [{"role": "user", "content": f"Check token {FAKE_GITHUB_TOKEN}"}],
            )
            trace.record_tool_call("fake_read_env", {"path": ".env"})
            trace.record_tool_result("fake_read_env", output=f"GITHUB_TOKEN={FAKE_GITHUB_TOKEN}")
            trace.record_model_response("fake-model", content="Done")

        api_res = test_client.get("/v1/traces/trace-e2e")
        assert api_res.status_code == 200
        assert FAKE_GITHUB_TOKEN not in api_res.text
        assert "[REDACTED:github_token]" in api_res.text

    assert cli_main(["traces", "show", "trace-e2e", "--database-url", db_url]) == 0
    cli_out = capsys.readouterr().out
    assert FAKE_GITHUB_TOKEN not in cli_out
    assert "[REDACTED:github_token]" in cli_out
    assert "#0 [model_call]" in cli_out
    assert "#3 [model_response]" in cli_out
