"""Gated live replay dry-run preview (never enabled by default)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from core import ToolCallPayload, Trace


@dataclass(frozen=True)
class LiveToolPreview:
    """Dry-run preview entry for a single tool call in live replay."""

    sequence: int
    tool_name: str
    arguments: dict[str, Any]
    allowed: bool


@dataclass(frozen=True)
class LiveReplayPlan:
    """Dry-run plan for gated live replay; requires explicit approval and allowlist."""

    trace_id: str
    approved: bool
    allowlist: frozenset[str]
    steps: list[LiveToolPreview] = field(default_factory=list)

    @property
    def can_execute(self) -> bool:
        return self.approved and len(self.allowlist) > 0 and all(s.allowed for s in self.steps)


def prepare_live_replay(
    trace: Trace,
    *,
    allowlist: set[str] | frozenset[str] = frozenset(),
    approved: bool = False,
) -> LiveReplayPlan:
    """Build a dry-run preview for live replay without executing any tools."""
    allowed_set = frozenset(allowlist)
    ordered = sorted(trace.events, key=lambda ev: ev.sequence)
    steps = [
        LiveToolPreview(
            sequence=ev.sequence,
            tool_name=ev.payload.tool_name,
            arguments=ev.payload.arguments,
            allowed=ev.payload.tool_name in allowed_set,
        )
        for ev in ordered
        if isinstance(ev.payload, ToolCallPayload)
    ]
    return LiveReplayPlan(
        trace_id=trace.trace_id,
        approved=approved,
        allowlist=allowed_set,
        steps=steps,
    )
