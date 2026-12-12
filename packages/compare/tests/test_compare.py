from datetime import UTC, datetime

from compare import align_tool_calls, compare_traces, extract_tool_calls
from core import Event, ToolCallPayload, ToolResultPayload, Trace


def test_extract_tool_calls_normalizes_args_and_pairs_results() -> None:
    ts = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)
    trace = Trace(
        trace_id="t1",
        started_at=ts,
        events=[
            Event(
                trace_id="t1",
                span_id="s1",
                sequence=0,
                timestamp=ts,
                payload=ToolCallPayload(tool_name="read", arguments={"b": 2, "a": 1}),
            ),
            Event(
                trace_id="t1",
                span_id="s1",
                sequence=1,
                timestamp=ts,
                payload=ToolResultPayload(tool_name="read", output="ok", is_error=False),
            ),
        ],
    )
    calls = extract_tool_calls(trace)
    assert len(calls) == 1
    assert calls[0].key == ("read", '{"a": 1, "b": 2}')
    assert calls[0].output == "ok"


def test_align_tool_calls_produces_equal_modify_insert_blocks() -> None:
    ts = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)

    def _trace(tid: str, tools: list[tuple[str, dict[str, object]]]) -> Trace:
        return Trace(
            trace_id=tid,
            started_at=ts,
            events=[
                Event(
                    trace_id=tid,
                    span_id="s1",
                    sequence=i,
                    timestamp=ts,
                    payload=ToolCallPayload(tool_name=name, arguments=args),
                )
                for i, (name, args) in enumerate(tools)
            ],
        )

    left = extract_tool_calls(_trace("a", [("ls", {}), ("read", {"p": "a.py"})]))
    right = extract_tool_calls(_trace("b", [("ls", {}), ("read", {"p": "b.py"}), ("pytest", {})]))
    blocks = align_tool_calls(left, right)
    assert [(b.op, len(b.left), len(b.right)) for b in blocks] == [
        ("equal", 1, 1),
        ("modify", 1, 2),
    ]


def test_compare_traces_reports_output_and_error_diffs() -> None:
    ts = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)

    def _trace(tid: str, output: object, is_error: bool) -> Trace:
        return Trace(
            trace_id=tid,
            started_at=ts,
            events=[
                Event(
                    trace_id=tid,
                    span_id="s1",
                    sequence=0,
                    timestamp=ts,
                    payload=ToolCallPayload(tool_name="read", arguments={"path": "a.py"}),
                ),
                Event(
                    trace_id=tid,
                    span_id="s1",
                    sequence=1,
                    timestamp=ts,
                    payload=ToolResultPayload(tool_name="read", output=output, is_error=is_error),
                ),
            ],
        )

    result = compare_traces(_trace("left", "hello", False), _trace("right", "bye", True))
    assert result.has_differences is True
    assert result.blocks[0].op == "equal"
    assert len(result.diffs) == 1
    assert result.diffs[0].output_changed is True
    assert result.diffs[0].error_changed is True
    assert (result.diffs[0].left_output, result.diffs[0].right_output) == ("hello", "bye")
    assert (result.diffs[0].left_error, result.diffs[0].right_error) == (False, True)
