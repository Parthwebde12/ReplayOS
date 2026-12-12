"""Output and error diffing for aligned ReplayOS traces."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from compare import AlignedBlock, AlignOp, align_tool_calls, extract_tool_calls
from core import Trace


@dataclass(frozen=True)
class ToolDiff:
    """Difference detected between aligned tool calls or diverged blocks."""

    op: AlignOp
    tool_name: str
    left_output: Any = None
    right_output: Any = None
    left_error: bool = False
    right_error: bool = False
    output_changed: bool = False
    error_changed: bool = False


@dataclass(frozen=True)
class CompareResult:
    """Full comparison result between two traces."""

    left_trace_id: str
    right_trace_id: str
    blocks: list[AlignedBlock]
    diffs: list[ToolDiff]

    @property
    def has_differences(self) -> bool:
        return len(self.diffs) > 0 or any(b.op != "equal" for b in self.blocks)


def compare_traces(left: Trace, right: Trace) -> CompareResult:
    """Align two traces by tool-call sequence and diff outputs and errors."""
    blocks = align_tool_calls(extract_tool_calls(left), extract_tool_calls(right))
    diffs: list[ToolDiff] = []

    for block in blocks:
        if block.op == "equal":
            for l_call, r_call in zip(block.left, block.right, strict=True):
                out_changed = l_call.output != r_call.output
                err_changed = l_call.is_error != r_call.is_error
                if out_changed or err_changed:
                    diffs.append(
                        ToolDiff(
                            op="equal",
                            tool_name=l_call.tool_name,
                            left_output=l_call.output,
                            right_output=r_call.output,
                            left_error=l_call.is_error,
                            right_error=r_call.is_error,
                            output_changed=out_changed,
                            error_changed=err_changed,
                        )
                    )
        else:
            for l_call in block.left:
                diffs.append(
                    ToolDiff(
                        op=block.op,
                        tool_name=l_call.tool_name,
                        left_output=l_call.output,
                        left_error=l_call.is_error,
                        output_changed=True,
                        error_changed=l_call.is_error,
                    )
                )
            for r_call in block.right:
                diffs.append(
                    ToolDiff(
                        op=block.op,
                        tool_name=r_call.tool_name,
                        right_output=r_call.output,
                        right_error=r_call.is_error,
                        output_changed=True,
                        error_changed=r_call.is_error,
                    )
                )

    return CompareResult(
        left_trace_id=left.trace_id,
        right_trace_id=right.trace_id,
        blocks=blocks,
        diffs=diffs,
    )
