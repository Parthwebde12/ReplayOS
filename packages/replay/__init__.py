"""ReplayOS trace replay engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from core import Event, Trace
from replay.live import LiveReplayPlan, LiveToolPreview, prepare_live_replay
from replay.mock import Divergence, MockReplayer, MockReplayResult

ReplayMode = Literal["inspect", "mock", "live"]

__all__ = [
    "Divergence",
    "LiveReplayPlan",
    "LiveToolPreview",
    "MockReplayResult",
    "MockReplayer",
    "ReplayMode",
    "ReplayStep",
    "inspect_trace",
    "prepare_live_replay",
]


@dataclass(frozen=True)
class ReplayStep:
    """Single read-only step in an inspect replay."""

    index: int
    event: Event


def inspect_trace(trace: Trace) -> list[ReplayStep]:
    """Return trace events ordered by sequence for read-only inspection."""
    ordered = sorted(trace.events, key=lambda ev: ev.sequence)
    return [ReplayStep(index=idx, event=ev) for idx, ev in enumerate(ordered)]
