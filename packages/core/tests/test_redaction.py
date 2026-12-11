import logging

import pytest

from core import (
    CustomPattern,
    Event,
    InvalidRedactionPatternError,
    ModelCallPayload,
    ModelResponsePayload,
    RedactionEngine,
    ToolResultPayload,
    redact_event,
)

# Synthetic fake secret fixtures (never real credentials).
FAKE_AWS_KEY = "AKIA1234567890ABCDEF"
FAKE_GH_TOKEN = "ghp_" + ("a1B2c3D4e5" * 4)
FAKE_ANTHROPIC_KEY = "sk-ant-api03-" + ("Z9y8X7w6V5" * 3)
FAKE_OPENAI_KEY = "sk-proj-" + ("AbCdEf1234" * 3)
FAKE_JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.sIgNaTuReVaLuE12345"
FAKE_PEM = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEAtest\n-----END RSA PRIVATE KEY-----"


@pytest.mark.parametrize(
    ("raw", "expected_marker"),
    [
        (f"aws={FAKE_AWS_KEY}", "[REDACTED:aws_key]"),
        (f"token {FAKE_GH_TOKEN}", "[REDACTED:github_token]"),
        (f"key {FAKE_ANTHROPIC_KEY}", "[REDACTED:anthropic_key]"),
        (f"key {FAKE_OPENAI_KEY}", "[REDACTED:openai_key]"),
        (f"jwt={FAKE_JWT}", "[REDACTED:jwt]"),
        (FAKE_PEM, "[REDACTED:private_key]"),
        ("Authorization: Bearer secret-bearer-12345", "[REDACTED:auth_header]"),
        ("Cookie: session=xyz987; theme=dark", "[REDACTED:cookie]"),
        ("db_password=super_secret_pw", "[REDACTED:secret_key]"),
    ],
)
def test_positive_secret_format_fixtures(raw: str, expected_marker: str) -> None:
    engine = RedactionEngine()
    redacted = engine.redact_string(raw)
    assert expected_marker in redacted
    for secret in (
        FAKE_AWS_KEY,
        FAKE_GH_TOKEN,
        FAKE_ANTHROPIC_KEY,
        FAKE_OPENAI_KEY,
        FAKE_JWT,
        "MIIEowIBAAKCAQEAtest",
        "secret-bearer-12345",
        "xyz987",
        "super_secret_pw",
    ):
        assert secret not in redacted


@pytest.mark.parametrize(
    "benign_text",
    [
        "hello world, let's inspect packages/core/events.py",
        "short prefix sk-1234 and AKIA123 are not full keys",
        "eyJ.not.jwt",
        "prompt_tokens=150 completion_tokens=42",
    ],
)
def test_negative_text_fixtures_untouched(benign_text: str) -> None:
    engine = RedactionEngine()
    assert engine.redact_string(benign_text) == benign_text


def test_header_and_secret_key_dict_redaction_with_negative_fixtures() -> None:
    engine = RedactionEngine()
    payload = {
        "headers": {
            "Authorization": "Bearer top-secret-token",
            "Cookie": "sid=abc123",
            "Content-Type": "application/json",
        },
        "x-api-key": "my-api-key-value",
        "db_password": "hunter2password",
        "webhook_signing_key": "R9$kP2!mN8#vQ4@zL7*wX1^cB",
        "usage": {
            "prompt_tokens": 120,
            "completion_tokens": 45,
            "max_tokens": 1024,
            "token_count": 165,
        },
        "items": [{"nested_secret": "do-not-leak"}, "ok-string"],
    }

    result = engine.redact_value(payload)
    # Original dict is not mutated.
    assert payload["db_password"] == "hunter2password"

    assert result["headers"]["Authorization"] == "[REDACTED:auth_header]"
    assert result["headers"]["Cookie"] == "[REDACTED:cookie]"
    assert result["headers"]["Content-Type"] == "application/json"
    assert result["x-api-key"] == "[REDACTED:secret_key]"
    assert result["db_password"] == "[REDACTED:secret_key]"
    assert result["webhook_signing_key"] == "[REDACTED:secret_key]"
    assert result["usage"] == {
        "prompt_tokens": 120,
        "completion_tokens": 45,
        "max_tokens": 1024,
        "token_count": 165,
    }
    assert result["items"] == [{"nested_secret": "[REDACTED:secret_key]"}, "ok-string"]


def test_custom_redaction_patterns_and_validation() -> None:
    engine = RedactionEngine.from_custom_patterns(
        [CustomPattern(pattern=r"INTERNAL-[A-Z0-9]{8}", rule_type="internal_id")]
    )
    assert engine.redact_string("id=INTERNAL-AB12CD34") == "id=[REDACTED:internal_id]"

    with pytest.raises(InvalidRedactionPatternError):
        RedactionEngine.from_custom_patterns(["[unclosed("])

    with pytest.raises(InvalidRedactionPatternError):
        RedactionEngine.from_custom_patterns([""])

    with pytest.raises(InvalidRedactionPatternError):
        RedactionEngine.from_custom_patterns(["a*"])

    with pytest.raises(InvalidRedactionPatternError):
        RedactionEngine.from_custom_patterns([CustomPattern(pattern="foo", rule_type="bad type!")])


def test_redact_event_is_idempotent_and_never_logs_secrets(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    event = Event(
        trace_id="trace-redaction",
        span_id="span-1",
        sequence=0,
        payload=ModelCallPayload(
            model="gpt-4o",
            messages=[{"role": "user", "content": f"Use key {FAKE_OPENAI_KEY}"}],
            parameters={"api_key": "inline-secret-value"},
        ),
        metadata={"Authorization": f"Bearer {FAKE_JWT}"},
    )

    first = redact_event(event)
    second = redact_event(first)

    assert first == second
    assert isinstance(first.payload, ModelCallPayload)
    assert first.payload.messages[0]["content"] == "Use key [REDACTED:openai_key]"
    assert first.payload.parameters["api_key"] == "[REDACTED:secret_key]"
    assert first.metadata["Authorization"] == "[REDACTED:auth_header]"

    log_output = "\n".join(record.getMessage() for record in caplog.records)
    assert FAKE_OPENAI_KEY not in log_output
    assert FAKE_JWT not in log_output
    assert "inline-secret-value" not in log_output


def test_redact_event_preserves_usage_and_non_secret_fields() -> None:
    event = Event(
        trace_id="trace-ok",
        span_id="span-2",
        sequence=1,
        payload=ModelResponsePayload(
            model="claude-3-7-sonnet",
            content="All good",
            usage={"prompt_tokens": 10, "completion_tokens": 5},
        ),
    )
    redacted = redact_event(event)
    assert redacted == event

    tool_event = Event(
        trace_id="trace-ok",
        span_id="span-3",
        sequence=2,
        payload=ToolResultPayload(tool_name="bash", output=FAKE_GH_TOKEN),
    )
    redacted_tool = redact_event(tool_event)
    assert isinstance(redacted_tool.payload, ToolResultPayload)
    assert redacted_tool.payload.output == "[REDACTED:github_token]"
