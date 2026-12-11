"""HTTP and protocol transports for the ReplayOS Python SDK."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Protocol

import httpx

from core import Event

logger = logging.getLogger(__name__)


class Transport(Protocol):
    """Protocol for sending batches of ReplayOS events."""

    def send_events(self, events: Sequence[Event]) -> None:
        """Send a batch of events to a collector."""
        ...

    def close(self) -> None:
        """Release any underlying transport resources."""
        ...


class HttpTransport:
    """Failure-safe HTTP transport posting event batches to the ReplayOS collector."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8742",
        *,
        token: str | None = None,
        timeout: float = 5.0,
        client: httpx.Client | None = None,
    ) -> None:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._owns_client = client is None
        self._client = client or httpx.Client(base_url=base_url, headers=headers, timeout=timeout)

    def send_events(self, events: Sequence[Event]) -> None:
        if not events:
            return
        payload = {"events": [event.model_dump(mode="json") for event in events]}
        try:
            response = self._client.post("/v1/events", json=payload)
            response.raise_for_status()
        except Exception as exc:  # noqa: BLE001 — SDK must never crash the host agent
            logger.warning(
                "ReplayOS transport failed (%s); %d event(s) dropped",
                type(exc).__name__,
                len(events),
            )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
