"""Realistic simulated coding-agent demo for ReplayOS (no real LLM or tool calls)."""

from __future__ import annotations

import time
from pathlib import Path

from sdk_python import ReplayClient

FAKE_OPENAI_KEY = "sk-proj-" + ("AbCdEf1234" * 3)


def main() -> None:
    token_path = Path(".replayos/token")
    if not token_path.exists():
        raise SystemExit("Start the collector first: uv run replayos serve")

    token = token_path.read_text(encoding="utf-8").strip()
    print("Starting ReplayOS agent demo...\n")

    with ReplayClient(token=token, batch_size=1) as client:
        trace = client.start_trace()

        print("1. User prompt received (contains a fake API key to show redaction)")
        trace.record_model_call(
            "gpt-4o",
            [
                {
                    "role": "user",
                    "content": (
                        "Fix the failing checkout discount test in src/checkout.py. "
                        f"Use key {FAKE_OPENAI_KEY} if needed."
                    ),
                }
            ],
        )
        time.sleep(0.4)

        print("2. Agent calling read_file(src/checkout.py)")
        trace.record_tool_call("read_file", {"path": "src/checkout.py"})
        trace.record_tool_result(
            "read_file",
            output=(
                "def apply_discount(total: float, discount: float) -> float:\n"
                "    return total - discount\n"
            ),
            duration_ms=4,
        )
        time.sleep(0.4)

        print("3. Agent calling run_tests(tests/test_checkout.py)")
        trace.record_tool_call("run_tests", {"target": "tests/test_checkout.py"})
        trace.record_tool_result(
            "run_tests",
            output=(
                "FAILED tests/test_checkout.py::test_discount_clamps_to_zero "
                "(AssertionError: -5.0 != 0.0)"
            ),
            duration_ms=142,
        )
        time.sleep(0.4)

        print("4. Agent calling edit_file(src/checkout.py)")
        trace.record_tool_call(
            "edit_file",
            {
                "path": "src/checkout.py",
                "change": "return max(0.0, total - discount)",
            },
        )
        trace.record_tool_result("edit_file", output="Updated src/checkout.py", duration_ms=6)
        time.sleep(0.4)

        print("5. Agent re-running tests")
        trace.record_tool_call("run_tests", {"target": "tests/test_checkout.py"})
        trace.record_tool_result(
            "run_tests",
            output="1 passed in 0.14s",
            duration_ms=138,
        )
        time.sleep(0.3)

        trace.record_model_response(
            "gpt-4o",
            content=(
                "Fixed apply_discount in src/checkout.py to clamp the result to 0.0. "
                "All tests pass."
            ),
        )

        print(f"\nRecorded demo trace: {trace.trace_id}")
        print(f"Inspect it with: uv run replayos traces show {trace.trace_id}")
        print(f"Replay it with:  uv run replayos replay {trace.trace_id} --mode inspect")


if __name__ == "__main__":
    main()
