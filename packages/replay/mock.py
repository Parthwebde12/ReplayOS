"""Mock replay engine that re-runs tool calls against recorded responses."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core import ToolCallPayload, ToolResultPayload, Trace


@dataclass(frozen=True)
class Divergence:
    """Recorded mismatch between an expected tool call and a mock-replay call."""

    step: int
    expected_tool: str | None
    expected_args: dict[str, Any] | None
    actual_tool: str
    actual_args: dict[str, Any]
    reason: str


@dataclass(frozen=True)
class MockReplayResult:
    """Summary of a completed mock replay session."""

    trace_id: str
    matched_calls: int
    divergences: list[Divergence]
    unconsumed_calls: int


class MockReplayer:
    """Re-run agent tool calls against recorded responses without real execution."""

    def __init__(self, trace: Trace) -> None:
        self.trace_id = trace.trace_id
        ordered = sorted(trace.events, key=lambda ev: ev.sequence)
        self._recorded: list[tuple[ToolCallPayload, ToolResultPayload | None]] = []

        pending_calls: list[ToolCallPayload] = []
        for ev in ordered:
            if isinstance(ev.payload, ToolCallPayload):
                pending_calls.append(ev.payload)
            elif isinstance(ev.payload, ToolResultPayload):
                matched = False
                for idx, call in enumerate(pending_calls):
                    if call.tool_name == ev.payload.tool_name:
                        self._recorded.append((pending_calls.pop(idx), ev.payload))
                        matched = True
                        break
                if not matched:
                    self._recorded.append(
                        (ToolCallPayload(tool_name=ev.payload.tool_name, arguments={}), ev.payload)
                    )
        for leftover in pending_calls:
            self._recorded.append((leftover, None))

        self._cursor = 0
        self._matched = 0
        self._divergences: list[Divergence] = []

    def call_tool(
        self, tool_name: str, arguments: dict[str, Any] | None = None
    ) -> ToolResultPayload:
        """Return recorded output if (tool_name, arguments) matches; else record divergence."""
        actual_args = arguments or {}
        step = self._cursor
        if self._cursor >= len(self._recorded):
            return self._record_divergence(
                step, None, None, tool_name, actual_args, "unexpected extra tool call"
            )

        expected_call, recorded_result = self._recorded[self._cursor]
        self._cursor += 1

        if expected_call.tool_name != tool_name:
            return self._record_divergence(
                step,
                expected_call.tool_name,
                expected_call.arguments,
                tool_name,
                actual_args,
                "tool name mismatch",
            )

        if expected_call.arguments != actual_args:
            return self._record_divergence(
                step,
                expected_call.tool_name,
                expected_call.arguments,
                tool_name,
                actual_args,
                "tool arguments mismatch",
            )

        self._matched += 1
        return recorded_result or ToolResultPayload(
            tool_name=tool_name, output=None, is_error=False
        )

    def _record_divergence(
        self,
        step: int,
        expected_tool: str | None,
        expected_args: dict[str, Any] | None,
        actual_tool: str,
        actual_args: dict[str, Any],
        reason: str,
    ) -> ToolResultPayload:
        self._divergences.append(
            Divergence(
                step=step,
                expected_tool=expected_tool,
                expected_args=expected_args,
                actual_tool=actual_tool,
                actual_args=actual_args,
                reason=reason,
            )
        )
        return ToolResultPayload(
            tool_name=actual_tool, output=f"Divergence: {reason}", is_error=True
        )

    def finish(self) -> MockReplayResult:
        """Return summary of matched calls, divergences, and unconsumed calls."""
        return MockReplayResult(
            trace_id=self.trace_id,
            matched_calls=self._matched,
            divergences=list(self._divergences),
            unconsumed_calls=max(0, len(self._recorded) - self._cursor),
        )
