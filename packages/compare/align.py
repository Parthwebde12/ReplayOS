"""LCS-style sequence alignment for tool-call runs."""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from compare import ToolCallRecord

AlignOp = Literal["equal", "insert", "delete", "modify"]


@dataclass(frozen=True)
class AlignedBlock:
    """Aligned region between two tool-call sequences."""

    op: AlignOp
    left: list[ToolCallRecord]
    right: list[ToolCallRecord]


def align_tool_calls(
    left: list[ToolCallRecord],
    right: list[ToolCallRecord],
) -> list[AlignedBlock]:
    """Align two tool-call sequences on (tool_name, normalized_args)."""
    left_keys = [item.key for item in left]
    right_keys = [item.key for item in right]
    matcher = SequenceMatcher(a=left_keys, b=right_keys, autojunk=False)
    blocks: list[AlignedBlock] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        op: AlignOp = "modify" if tag == "replace" else tag
        blocks.append(AlignedBlock(op=op, left=left[i1:i2], right=right[j1:j2]))
    return blocks
