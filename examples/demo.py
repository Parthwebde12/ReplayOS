"""Minimal simulated coding-agent demo for ReplayOS (no real LLM or tool calls)."""

from __future__ import annotations

from pathlib import Path

from sdk_python import ReplayClient

FAKE_OPENAI_KEY = "sk-proj-" + ("AbCdEf1234" * 3)


def main() -> None:
    token_path = Path(".replayos/token")
    if not token_path.exists():
        raise SystemExit("Start the collector first: uv run replayos serve")

    token = token_path.read_text(encoding="utf-8").strip()
    with ReplayClient(token=token, batch_size=1) as client:
        trace = client.start_trace()
        trace.record_model_call(
            "fake-model",
            [{"role": "user", "content": f"Check config with {FAKE_OPENAI_KEY}"}],
        )
        trace.record_tool_call("read_file", {"path": "README.md"})
        trace.record_tool_result("read_file", output="ok")
        trace.record_model_response("fake-model", content="Done")
        print(f"Recorded demo trace: {trace.trace_id}")


if __name__ == "__main__":
    main()
