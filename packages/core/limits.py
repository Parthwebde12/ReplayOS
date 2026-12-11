"""Size limit constants and deterministic payload truncation for ReplayOS."""

from __future__ import annotations

from typing import Any

from core.events import Event

DEFAULT_MAX_EVENT_BYTES = 1024 * 1024  # 1 MiB
DEFAULT_MAX_TRACE_BYTES = 50 * 1024 * 1024  # 50 MiB

_TRUNCATION_SUFFIX = "... [TRUNCATED]"
_PROTECTED_STRING_FIELDS = frozenset({"event_type", "model", "tool_name", "error_type"})


def measure_event_bytes(event: Event) -> int:
    """Return the UTF-8 JSON byte length of an event."""
    return len(event.model_dump_json().encode("utf-8"))


def _truncate_str(value: str, max_chars: int) -> str:
    if len(value) <= max_chars:
        return value
    if max_chars <= len(_TRUNCATION_SUFFIX):
        return _TRUNCATION_SUFFIX[:max_chars]
    return value[: max_chars - len(_TRUNCATION_SUFFIX)] + _TRUNCATION_SUFFIX


def _shrink_value(
    value: Any,
    *,
    max_str_chars: int,
    max_items: int,
    field_name: str | None = None,
) -> Any:
    if isinstance(value, str):
        if field_name in _PROTECTED_STRING_FIELDS:
            return value
        return _truncate_str(value, max_str_chars)
    if isinstance(value, list):
        kept = [
            _shrink_value(item, max_str_chars=max_str_chars, max_items=max_items)
            for item in value[:max_items]
        ]
        return kept
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for index, (key, item) in enumerate(value.items()):
            key_str = str(key)
            if key_str not in _PROTECTED_STRING_FIELDS and index >= max_items:
                break
            result[key_str] = _shrink_value(
                item,
                max_str_chars=max_str_chars,
                max_items=max_items,
                field_name=key_str,
            )
        return result
    return value


def enforce_event_size_limit(
    event: Event,
    *,
    max_bytes: int = DEFAULT_MAX_EVENT_BYTES,
) -> Event:
    """Truncate an event's payload and metadata when it exceeds max_bytes."""
    if max_bytes < 1:
        raise ValueError(f"max_bytes must be >= 1, got {max_bytes}")

    original_size = measure_event_bytes(event)
    if original_size <= max_bytes:
        return event

    base_data = event.model_dump(mode="python")
    base_data["truncated"] = True
    base_data["original_size_bytes"] = original_size

    str_cap = max(32, max_bytes // 2)
    item_cap = 256
    candidate = Event.model_validate(base_data)

    for _ in range(16):
        shrunk_data = dict(base_data)
        shrunk_data["payload"] = _shrink_value(
            base_data["payload"],
            max_str_chars=str_cap,
            max_items=item_cap,
        )
        shrunk_data["metadata"] = _shrink_value(
            base_data["metadata"],
            max_str_chars=str_cap,
            max_items=item_cap,
        )
        candidate = Event.model_validate(shrunk_data)
        if measure_event_bytes(candidate) <= max_bytes:
            return candidate
        if str_cap <= 16 and item_cap <= 1:
            break
        str_cap = max(16, str_cap // 2)
        item_cap = max(1, item_cap // 2)

    # Final fallback: drop optional collections if payload/metadata still exceed max_bytes.
    minimal_data = dict(base_data)
    minimal_data["metadata"] = {}
    payload = dict(base_data["payload"])
    for key in ("messages", "tool_calls", "usage", "parameters", "arguments", "details"):
        if key in payload:
            payload[key] = [] if isinstance(payload[key], list) else {}
    for key in ("content", "output", "message", "traceback"):
        if key in payload and isinstance(payload[key], str):
            payload[key] = _truncate_str(payload[key], 16)
        elif key in payload and payload[key] is not None:
            payload[key] = "[TRUNCATED]"
    minimal_data["payload"] = payload
    return Event.model_validate(minimal_data)
