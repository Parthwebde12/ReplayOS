"""Recursive redaction engine for ReplayOS values and events."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from core.events import Event
from core.redaction.rules import (
    RedactionRule,
    classify_secret_key,
    compile_custom_rule,
    default_rules,
    format_redacted,
    is_redacted_placeholder,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CustomPattern:
    """User-defined regex redaction pattern configuration."""

    pattern: str
    rule_type: str = "custom"


@dataclass
class RedactionEngine:
    """Applies ordered redaction rules recursively over dicts, lists, and strings."""

    rules: list[RedactionRule] = field(default_factory=default_rules)

    @classmethod
    def from_custom_patterns(
        cls,
        patterns: Sequence[CustomPattern | tuple[str, str] | str],
    ) -> RedactionEngine:
        """Build a RedactionEngine combining built-in rules with custom patterns."""
        compiled_custom: list[RedactionRule] = []
        for item in patterns:
            if isinstance(item, CustomPattern):
                compiled_custom.append(compile_custom_rule(item.pattern, rule_type=item.rule_type))
            elif isinstance(item, tuple):
                rule_type, regex = item
                compiled_custom.append(compile_custom_rule(regex, rule_type=rule_type))
            else:
                compiled_custom.append(compile_custom_rule(item))
        return cls(rules=[*default_rules(), *compiled_custom])

    def redact_string(self, value: str) -> str:
        """Apply all string rules sequentially to a single string."""
        current = value
        for rule in self.rules:
            current, _ = rule.redact_string(current)
        return current

    def redact_value(self, value: Any) -> Any:
        """Recursively redact secrets inside dicts, lists, tuples, and strings."""
        if isinstance(value, str):
            return self.redact_string(value)
        if isinstance(value, list):
            return [self.redact_value(item) for item in value]
        if isinstance(value, tuple):
            return tuple(self.redact_value(item) for item in value)
        if isinstance(value, dict):
            redacted: dict[Any, Any] = {}
            for key, item in value.items():
                key_str = str(key)
                key_rule_type = classify_secret_key(key_str, item)
                if key_rule_type is not None and item is not None:
                    if isinstance(item, str) and is_redacted_placeholder(item):
                        redacted[key] = item
                    else:
                        redacted[key] = format_redacted(key_rule_type)
                else:
                    redacted[key] = self.redact_value(item)
            return redacted
        return value


_DEFAULT_ENGINE = RedactionEngine()


def redact_event(event: Event, *, engine: RedactionEngine | None = None) -> Event:
    """Return a copy of event with payload and metadata redacted.

    Raw secret values are never logged.
    """
    active_engine = engine or _DEFAULT_ENGINE
    payload_data = active_engine.redact_value(event.payload.model_dump(mode="python"))
    metadata_data = active_engine.redact_value(event.metadata)
    logger.debug("Redacted event_id=%s", event.event_id)
    return event.model_copy(
        update={
            "payload": type(event.payload).model_validate(payload_data),
            "metadata": metadata_data,
        }
    )
