from pathlib import Path

import pytest

from cli.main import main
from core import Event, ToolCallPayload, ToolResultPayload
from storage import StorageRepository, create_db_engine, create_session_factory, init_db


def _seed_trace(db_url: str, trace_id: str = "trace-cli-1") -> None:
    engine = create_db_engine(db_url)
    init_db(engine)
    repo = StorageRepository(create_session_factory(engine))
    repo.insert_events(
        [
            Event(
                trace_id=trace_id,
                span_id="span-1",
                sequence=0,
                payload=ToolCallPayload(tool_name="ls", arguments={"path": "."}),
            ),
            Event(
                trace_id=trace_id,
                span_id="span-1",
                sequence=1,
                payload=ToolResultPayload(tool_name="ls", output="ok"),
            ),
        ]
    )
    engine.dispose()


def test_serve_warns_on_non_loopback_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    called: dict[str, object] = {}

    def _fake_run(app: object, *, host: str, port: int) -> None:
        called["host"] = host
        called["port"] = port

    monkeypatch.setattr("cli.main.uvicorn.run", _fake_run)
    db_url = f"sqlite:///{(tmp_path / 'serve.db').as_posix()}"
    code = main(["serve", "--host", "0.0.0.0", "--port", "9000", "--database-url", db_url])
    assert code == 0
    assert called == {"host": "0.0.0.0", "port": 9000}
    assert "WARNING" in capsys.readouterr().err


def test_traces_list_show_and_delete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db_url = f"sqlite:///{(tmp_path / 'cli.db').as_posix()}"
    _seed_trace(db_url)

    assert main(["traces", "list", "--database-url", db_url]) == 0
    assert "trace-cli-1" in capsys.readouterr().out

    assert main(["traces", "show", "trace-cli-1", "--database-url", db_url]) == 0
    out = capsys.readouterr().out
    assert "#0 [tool_call]" in out

    monkeypatch.setattr("builtins.input", lambda _prompt: "n")
    assert main(["traces", "delete", "trace-cli-1", "--database-url", db_url]) == 0
    assert "Cancelled." in capsys.readouterr().out

    assert main(["traces", "delete", "trace-cli-1", "--yes", "--database-url", db_url]) == 0
    assert "Deleted trace trace-cli-1" in capsys.readouterr().out
    assert main(["traces", "show", "trace-cli-1", "--database-url", db_url]) == 1


def test_replay_inspect_and_refuse_unsafe_modes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_url = f"sqlite:///{(tmp_path / 'replay.db').as_posix()}"
    _seed_trace(db_url, "trace-replay")

    assert main(["replay", "trace-replay", "--mode", "inspect", "--database-url", db_url]) == 0
    out = capsys.readouterr().out
    assert "Replay (inspect): trace-replay" in out
    assert "[0] #0 tool_call" in out

    assert main(["replay", "trace-replay", "--mode", "mock", "--database-url", db_url]) == 2
    assert "Only --mode inspect is supported" in capsys.readouterr().err


def test_compare_reports_differences(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db_url = f"sqlite:///{(tmp_path / 'compare.db').as_posix()}"
    engine = create_db_engine(db_url)
    init_db(engine)
    repo = StorageRepository(create_session_factory(engine))
    repo.insert_events(
        [
            Event(
                trace_id="a",
                span_id="s1",
                sequence=0,
                payload=ToolCallPayload(tool_name="read", arguments={"path": "a.py"}),
            ),
            Event(
                trace_id="a",
                span_id="s1",
                sequence=1,
                payload=ToolResultPayload(tool_name="read", output="A"),
            ),
            Event(
                trace_id="b",
                span_id="s1",
                sequence=0,
                payload=ToolCallPayload(tool_name="read", arguments={"path": "b.py"}),
            ),
            Event(
                trace_id="b",
                span_id="s1",
                sequence=1,
                payload=ToolResultPayload(tool_name="read", output="B", is_error=True),
            ),
        ]
    )
    engine.dispose()

    assert main(["compare", "a", "b", "--database-url", db_url]) == 0
    out = capsys.readouterr().out
    assert "Compare: a vs b" in out
    assert "-" in out or "+" in out
