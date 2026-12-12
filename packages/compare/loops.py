"""Loop detection for repeated tool-call sequences in a trace."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, cast

from compare import ToolCallRecord


@dataclass(frozen=True)
class Loop:
    """A detected repeated tool-call sequence (a loop)."""

    tool_name: str
    normalized_args: str
    start_index: int
    end_index: int
    count: int

    @property
    def arguments(self) -> dict[str, Any]:
        """Parse normalized_args back into a dict."""
        return cast(dict[str, Any], json.loads(self.normalized_args))


def detect_loops(
    records: list[ToolCallRecord],
    *,
    min_repeats: int = 3,
) -> list[Loop]:
    """Detect consecutive repeated (tool_name, normalized_args) sequences.

    Returns a list of Loop objects for any tool call that repeats at least
    ``min_repeats`` times consecutively in the given record list.
    """
    if min_repeats < 2:
        raise ValueError(f"min_repeats must be >= 2, got {min_repeats}")

    loops: list[Loop] = []
    i = 0
    while i < len(records):
        current = records[i]
        run_start = i
        run_count = 1
        j = i + 1
        while j < len(records) and records[j].key == current.key:
            run_count += 1
            j += 1
        if run_count >= min_repeats:
            loops.append(
                Loop(
                    tool_name=current.tool_name,
                    normalized_args=current.normalized_args,
                    start_index=run_start,
                    end_index=j - 1,
                    count=run_count,
                )
            )
        i = j
    return loops
