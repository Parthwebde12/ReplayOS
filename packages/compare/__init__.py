"""ReplayOS trace comparison engine."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from core import ToolCallPayload, ToolResultPayload, Trace


@dataclass(frozen=True)
class ToolCallRecord:
    """Normalized tool call paired with its recorded result."""

    sequence: int
    tool_name: str
    normalized_args: str
    arguments: dict[str, Any]
    output: Any = None
    is_error: bool = False

    @property
    def key(self) -> tuple[str, str]:
        return (self.tool_name, self.normalized_args)


def extract_tool_calls(trace: Trace) -> list[ToolCallRecord]:
    """Extract ordered tool calls paired with their results from a trace."""
    ordered = sorted(trace.events, key=lambda ev: ev.sequence)
    records: list[ToolCallRecord] = []
    pending: list[tuple[int, ToolCallPayload]] = []

    for ev in ordered:
        if isinstance(ev.payload, ToolCallPayload):
            pending.append((ev.sequence, ev.payload))
        elif isinstance(ev.payload, ToolResultPayload):
            for idx, (seq, call) in enumerate(pending):
                if call.tool_name == ev.payload.tool_name:
                    pending.pop(idx)
                    records.append(
                        ToolCallRecord(
                            sequence=seq,
                            tool_name=call.tool_name,
                            normalized_args=json.dumps(call.arguments, sort_keys=True),
                            arguments=call.arguments,
                            output=ev.payload.output,
                            is_error=ev.payload.is_error,
                        )
                    )
                    break

    for seq, call in pending:
        records.append(
            ToolCallRecord(
                sequence=seq,
                tool_name=call.tool_name,
                normalized_args=json.dumps(call.arguments, sort_keys=True),
                arguments=call.arguments,
            )
        )
    return sorted(records, key=lambda r: r.sequence)


from compare.align import AlignedBlock, AlignOp, align_tool_calls  # noqa: E402
from compare.diff import CompareResult, ToolDiff, compare_traces  # noqa: E402
from compare.loops import Loop, detect_loops  # noqa: E402

__all__ = [
    "AlignOp",
    "AlignedBlock",
    "CompareResult",
    "Loop",
    "ToolCallRecord",
    "ToolDiff",
    "align_tool_calls",
    "compare_traces",
    "detect_loops",
    "extract_tool_calls",
]
