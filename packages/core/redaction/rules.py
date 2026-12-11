"""Redaction rules, built-in secret patterns, and custom pattern validation."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Protocol

_REDACTED_MARKER_RE = re.compile(r"^\[REDACTED:[a-zA-Z0-9_-]+\]$")


class InvalidRedactionPatternError(ValueError):
    """Raised when a user-defined redaction pattern is invalid or unsafe."""


def format_redacted(rule_type: str) -> str:
    """Format the canonical redaction placeholder."""
    return f"[REDACTED:{rule_type}]"


def is_redacted_placeholder(value: str) -> bool:
    """Return True if value is already a ReplayOS redaction placeholder."""
    return _REDACTED_MARKER_RE.fullmatch(value.strip()) is not None


def _shannon_entropy(value: str) -> float:
    if not value:
        return 0.0
    counts: dict[str, int] = {}
    for ch in value:
        counts[ch] = counts.get(ch, 0) + 1
    length = len(value)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())


class RedactionRule(Protocol):
    """Protocol implemented by string and key-based redaction rules."""

    @property
    def rule_type(self) -> str:
        """Identifier used in [REDACTED:<rule_type>]."""
        ...

    def redact_string(self, value: str) -> tuple[str, int]:
        """Return (redacted_string, replacement_count)."""
        ...


@dataclass(frozen=True)
class RegexRedactionRule:
    """Regex-based rule that replaces matches (or group 1) with [REDACTED:<type>]."""

    rule_type: str
    pattern: re.Pattern[str]
    replace_group: int = 0

    def redact_string(self, value: str) -> tuple[str, int]:
        if not value or is_redacted_placeholder(value):
            return value, 0

        replacements = 0
        placeholder = format_redacted(self.rule_type)

        def _replace(match: re.Match[str]) -> str:
            nonlocal replacements
            target = match.group(self.replace_group)
            if not target or is_redacted_placeholder(target):
                return match.group(0)
            replacements += 1
            if self.replace_group == 0:
                return placeholder
            start, end = match.span(self.replace_group)
            base_start = match.start(0)
            full = match.group(0)
            return full[: start - base_start] + placeholder + full[end - base_start :]

        result = self.pattern.sub(_replace, value)
        return result, replacements


@dataclass(frozen=True)
class InlineKeySecretRule:
    """Redacts inline `key=secret` / `key: secret` pairs for secret-like key names."""

    rule_type: str = "secret_key"

    _PATTERN = re.compile(
        r"(?i)\b([a-z0-9_-]*(?:password|passwd|secret|api_key|apikey|access_token|"
        r"refresh_token|auth_token|private_key|client_secret|bearer_token)[a-z0-9_-]*)"
        r"(\s*[:=]\s*)(?:\"([^\r\n\"]{4,})\"|'([^\r\n']{4,})'|([^\s,;\"']{4,}))"
    )

    def redact_string(self, value: str) -> tuple[str, int]:
        if not value or is_redacted_placeholder(value):
            return value, 0

        replacements = 0
        placeholder = format_redacted(self.rule_type)

        def _replace(match: re.Match[str]) -> str:
            nonlocal replacements
            secret_val = match.group(3) or match.group(4) or match.group(5) or ""
            if is_redacted_placeholder(secret_val):
                return match.group(0)
            replacements += 1
            return f"{match.group(1)}{match.group(2)}{placeholder}"

        return self._PATTERN.sub(_replace, value), replacements


_AUTH_HEADER_KEYS = frozenset({"authorization", "proxy_authorization"})
_COOKIE_HEADER_KEYS = frozenset({"cookie", "set_cookie", "cookies"})
_EXACT_SECRET_KEYS = frozenset(
    {
        "password",
        "passwd",
        "secret",
        "token",
        "api_key",
        "apikey",
        "access_token",
        "refresh_token",
        "id_token",
        "auth_token",
        "bearer_token",
        "session_token",
        "client_secret",
        "private_key",
        "secret_key",
        "credential",
        "credentials",
        "x_api_key",
        "x_auth_token",
    }
)
_SECRET_KEY_SUFFIXES = (
    "_password",
    "_passwd",
    "_secret",
    "_api_key",
    "_apikey",
    "_access_token",
    "_refresh_token",
    "_id_token",
    "_auth_token",
    "_bearer_token",
    "_session_token",
    "_private_key",
    "_secret_key",
    "_credential",
    "_credentials",
)
_SECRET_HINT_PARTS = ("secret", "password", "passwd", "token", "key", "auth", "cred")
_NON_SECRET_COUNT_KEYS = frozenset(
    {
        "token_count",
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
        "input_tokens",
        "output_tokens",
        "max_tokens",
        "tokenizer",
        "token_limit",
    }
)


def _normalize_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", key.strip().lower()).strip("_")


def classify_secret_key(key: str, value: object = None) -> str | None:
    """Return redaction rule_type if a dict key (and optional value) is sensitive."""
    normalized = _normalize_key(key)
    if not normalized or normalized in _NON_SECRET_COUNT_KEYS:
        return None
    if normalized in _AUTH_HEADER_KEYS:
        return "auth_header"
    if normalized in _COOKIE_HEADER_KEYS:
        return "cookie"
    if normalized in _EXACT_SECRET_KEYS or normalized.endswith(_SECRET_KEY_SUFFIXES):
        return "secret_key"
    if (
        isinstance(value, str)
        and len(value) >= 16
        and not is_redacted_placeholder(value)
        and any(part in normalized for part in _SECRET_HINT_PARTS)
        and _shannon_entropy(value) >= 3.3
    ):
        return "secret_key"
    return None


def default_rules() -> list[RedactionRule]:
    """Return the built-in ordered list of ReplayOS redaction rules."""
    return [
        # Private key blocks first (multi-line or header-only).
        RegexRedactionRule(
            rule_type="private_key",
            pattern=re.compile(
                r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----"
                r"(?:[\s\S]*?-----END (?:[A-Z0-9 ]+ )?PRIVATE KEY-----)?"
            ),
        ),
        # Auth and cookie headers in raw text / logs.
        RegexRedactionRule(
            rule_type="auth_header",
            pattern=re.compile(r"(?im)^((?:proxy-)?authorization\s*:\s*)([^\r\n]+)$"),
            replace_group=2,
        ),
        RegexRedactionRule(
            rule_type="cookie",
            pattern=re.compile(r"(?im)^((?:set-)?cookie\s*:\s*)([^\r\n]+)$"),
            replace_group=2,
        ),
        # Known token/key formats (anthropic sk-ant- before generic openai sk-).
        RegexRedactionRule(
            rule_type="aws_key",
            pattern=re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
        ),
        RegexRedactionRule(
            rule_type="github_token",
            pattern=re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{36,}|github_pat_[A-Za-z0-9_]{22,})\b"),
        ),
        RegexRedactionRule(
            rule_type="anthropic_key",
            pattern=re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b"),
        ),
        RegexRedactionRule(
            rule_type="openai_key",
            pattern=re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"),
        ),
        RegexRedactionRule(
            rule_type="jwt",
            pattern=re.compile(
                r"\beyJ[A-Za-z0-9_-]{4,}\.eyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}\b"
            ),
        ),
        InlineKeySecretRule(),
    ]


def compile_custom_rule(pattern: str, *, rule_type: str = "custom") -> RegexRedactionRule:
    """Validate and compile a user-defined regex redaction rule safely."""
    clean_type = rule_type.strip()
    if not clean_type or not re.fullmatch(r"[a-zA-Z0-9_-]+", clean_type):
        raise InvalidRedactionPatternError(
            f"Invalid redaction rule_type {rule_type!r}; use letters, digits, '_' or '-'"
        )
    if not pattern:
        raise InvalidRedactionPatternError("Custom redaction pattern must not be empty")
    try:
        compiled = re.compile(pattern)
    except re.error as exc:
        raise InvalidRedactionPatternError(f"Invalid custom regex pattern: {exc}") from exc
    if compiled.search("") is not None:
        raise InvalidRedactionPatternError(
            "Custom redaction pattern must not match an empty string"
        )
    return RegexRedactionRule(rule_type=clean_type, pattern=compiled)
