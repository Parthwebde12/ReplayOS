import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  InvalidRedactionPatternError,
  RedactionEngine,
  redactEvent,
} from "../dist/redaction.js";
import { CURRENT_SCHEMA_VERSION, type Event } from "../dist/types.js";

// Synthetic fake secret fixtures (never real credentials).
const FAKE_AWS_KEY = "AKIA1234567890ABCDEF";
const FAKE_GH_TOKEN = `ghp_${"a1B2c3D4e5".repeat(4)}`;
const FAKE_ANTHROPIC_KEY = `sk-ant-api03-${"Z9y8X7w6V5".repeat(3)}`;
const FAKE_OPENAI_KEY = `sk-proj-${"AbCdEf1234".repeat(3)}`;
const FAKE_JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.sIgNaTuReVaLuE12345";
const FAKE_PEM =
  "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEAtest\n-----END RSA PRIVATE KEY-----";

describe("RedactionEngine string rules", () => {
  const positiveFixtures: Array<[string, string, string]> = [
    [`aws=${FAKE_AWS_KEY}`, "[REDACTED:aws_key]", FAKE_AWS_KEY],
    [`token ${FAKE_GH_TOKEN}`, "[REDACTED:github_token]", FAKE_GH_TOKEN],
    [`key ${FAKE_ANTHROPIC_KEY}`, "[REDACTED:anthropic_key]", FAKE_ANTHROPIC_KEY],
    [`key ${FAKE_OPENAI_KEY}`, "[REDACTED:openai_key]", FAKE_OPENAI_KEY],
    [`jwt=${FAKE_JWT}`, "[REDACTED:jwt]", FAKE_JWT],
    [FAKE_PEM, "[REDACTED:private_key]", "MIIEowIBAAKCAQEAtest"],
    [
      "Authorization: Bearer secret-bearer-12345",
      "[REDACTED:auth_header]",
      "secret-bearer-12345",
    ],
    ["Cookie: session=xyz987; theme=dark", "[REDACTED:cookie]", "xyz987"],
    ["db_password=super_secret_pw", "[REDACTED:secret_key]", "super_secret_pw"],
  ];

  it("redacts all positive secret format fixtures", () => {
    const engine = new RedactionEngine();
    for (const [raw, expectedMarker, secretSubstr] of positiveFixtures) {
      const redacted = engine.redactString(raw);
      assert.ok(redacted.includes(expectedMarker), `Expected ${expectedMarker} in ${redacted}`);
      assert.ok(!redacted.includes(secretSubstr), `Secret leaked in ${redacted}`);
    }
  });

  it("preserves header names while redacting multi-line auth and cookie headers", () => {
    const engine = new RedactionEngine();
    const raw = "Host: 127.0.0.1\nAuthorization: Bearer abcdef12345\nCookie: sid=secret999\n";
    const redacted = engine.redactString(raw);
    assert.equal(
      redacted,
      "Host: 127.0.0.1\nAuthorization: [REDACTED:auth_header]\nCookie: [REDACTED:cookie]\n",
    );
  });

  it("leaves negative benign text fixtures untouched", () => {
    const engine = new RedactionEngine();
    const benignTexts = [
      "hello world, let's inspect packages/core/events.py",
      "short prefix sk-1234 and AKIA123 are not full keys",
      "eyJ.not.jwt",
      "prompt_tokens=150 completion_tokens=42",
    ];
    for (const text of benignTexts) {
      assert.equal(engine.redactString(text), text);
    }
  });
});

describe("RedactionEngine object traversal", () => {
  it("redacts secret keys and high-entropy hint keys without mutating input", () => {
    const engine = new RedactionEngine();
    const payload = {
      headers: {
        Authorization: "Bearer top-secret-token",
        Cookie: "sid=abc123",
        "Content-Type": "application/json",
      },
      "x-api-key": "my-api-key-value",
      db_password: "hunter2password",
      webhook_signing_key: "R9$kP2!mN8#vQ4@zL7*wX1^cB",
      usage: {
        prompt_tokens: 120,
        completion_tokens: 45,
        max_tokens: 1024,
        token_count: 165,
      },
      items: [{ nested_secret: "do-not-leak" }, "ok-string"],
    };

    const result = engine.redactValue(payload);
    assert.equal(payload.db_password, "hunter2password");
    assert.equal(result.headers.Authorization, "[REDACTED:auth_header]");
    assert.equal(result.headers.Cookie, "[REDACTED:cookie]");
    assert.equal(result.headers["Content-Type"], "application/json");
    assert.equal(result["x-api-key"], "[REDACTED:secret_key]");
    assert.equal(result.db_password, "[REDACTED:secret_key]");
    assert.equal(result.webhook_signing_key, "[REDACTED:secret_key]");
    assert.deepEqual(result.usage, {
      prompt_tokens: 120,
      completion_tokens: 45,
      max_tokens: 1024,
      token_count: 165,
    });
    assert.deepEqual(result.items, [{ nested_secret: "[REDACTED:secret_key]" }, "ok-string"]);
  });
});

describe("Custom redaction patterns", () => {
  it("applies valid custom patterns and rejects invalid or empty-matching patterns", () => {
    const engine = RedactionEngine.fromCustomPatterns([
      { pattern: "INTERNAL-[A-Z0-9]{8}", ruleType: "internal_id" },
    ]);
    assert.equal(engine.redactString("id=INTERNAL-AB12CD34"), "id=[REDACTED:internal_id]");

    assert.throws(
      () => RedactionEngine.fromCustomPatterns(["[unclosed("]),
      InvalidRedactionPatternError,
    );
    assert.throws(() => RedactionEngine.fromCustomPatterns([""]), InvalidRedactionPatternError);
    assert.throws(() => RedactionEngine.fromCustomPatterns(["a*"]), InvalidRedactionPatternError);
    assert.throws(
      () => RedactionEngine.fromCustomPatterns([{ pattern: "foo", ruleType: "bad type!" }]),
      InvalidRedactionPatternError,
    );
  });
});

describe("redactEvent", () => {
  it("is idempotent and redacts payload and metadata", () => {
    const event: Event = {
      schema_version: CURRENT_SCHEMA_VERSION,
      event_id: "00000000-0000-4000-8000-000000000001",
      trace_id: "trace-redaction",
      span_id: "span-1",
      parent_span_id: null,
      sequence: 0,
      timestamp: "2026-12-17T00:00:00.000Z",
      event_type: "model_call",
      payload: {
        event_type: "model_call",
        model: "gpt-4o",
        messages: [{ role: "user", content: `Use key ${FAKE_OPENAI_KEY}` }],
        parameters: { api_key: "inline-secret-value" },
      },
      truncated: false,
      original_size_bytes: null,
      metadata: { Authorization: `Bearer ${FAKE_JWT}` },
    };

    const first = redactEvent(event);
    const second = redactEvent(first);

    assert.deepEqual(first, second);
    assert.equal(first.payload.event_type, "model_call");
    if (first.payload.event_type === "model_call") {
      assert.equal(first.payload.messages[0]?.content, "Use key [REDACTED:openai_key]");
      assert.equal(first.payload.parameters.api_key, "[REDACTED:secret_key]");
    }
    assert.equal(first.metadata.Authorization, "[REDACTED:auth_header]");
  });

  it("preserves benign events untouched", () => {
    const event: Event = {
      schema_version: CURRENT_SCHEMA_VERSION,
      event_id: "00000000-0000-4000-8000-000000000002",
      trace_id: "trace-ok",
      span_id: "span-2",
      parent_span_id: null,
      sequence: 1,
      timestamp: "2026-12-17T00:00:01.000Z",
      event_type: "model_response",
      payload: {
        event_type: "model_response",
        model: "claude-3-7-sonnet",
        content: "All good",
        tool_calls: [],
        usage: { prompt_tokens: 10, completion_tokens: 5 },
        finish_reason: "stop",
        latency_ms: 42,
      },
      truncated: false,
      original_size_bytes: null,
      metadata: {},
    };

    assert.deepEqual(redactEvent(event), event);
  });
});
