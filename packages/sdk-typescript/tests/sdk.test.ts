import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  CURRENT_SCHEMA_VERSION,
  HttpTransport,
  RedactionEngine,
  ReplayClient,
  type Event,
  type Transport,
} from "../dist/index.js";

const FAKE_OPENAI_KEY = `sk-proj-${"AbCdEf1234".repeat(3)}`;

class FakeTransport implements Transport {
  readonly batches: Event[][] = [];
  closed = false;

  async sendEvents(events: readonly Event[]): Promise<void> {
    this.batches.push([...events]);
  }

  async close(): Promise<void> {
    this.closed = true;
  }
}

describe("ReplayClient and TraceRecorder", () => {
  it("records ordered, redacted, batched events and flushes on close", async () => {
    const transport = new FakeTransport();
    const client = new ReplayClient({ transport, batchSize: 2 });
    const trace = client.startTrace("trace-sdk");

    const ev0 = trace.recordModelCall("gpt-4o", [
      { role: "user", content: `Use key ${FAKE_OPENAI_KEY}` },
    ]);
    const ev1 = trace.recordToolCall("read_file", {
      arguments: { path: "app.py" },
      spanId: "span-tool-1",
      parentSpanId: ev0.span_id,
    });
    const ev2 = trace.recordToolResult("read_file", {
      output: "ok",
      durationMs: 4.5,
      parentSpanId: "span-tool-1",
    });

    await client.close();

    assert.deepEqual([ev0.sequence, ev1.sequence, ev2.sequence], [0, 1, 2]);
    assert.equal(new Set([ev0.event_id, ev1.event_id, ev2.event_id]).size, 3);
    assert.equal(ev0.schema_version, CURRENT_SCHEMA_VERSION);
    assert.equal(ev1.parent_span_id, ev0.span_id);
    assert.ok(!Number.isNaN(Date.parse(ev0.timestamp)));
    assert.ok(!JSON.stringify(ev0).includes(FAKE_OPENAI_KEY));
    assert.equal(transport.batches.length, 2);
    assert.deepEqual(
      transport.batches.map((batch) => batch.length),
      [2, 1],
    );
    assert.equal(transport.closed, true);
  });

  it("supports model_response and error event helpers with metadata", async () => {
    const transport = new FakeTransport();
    const engine = RedactionEngine.fromCustomPatterns([
      { pattern: "SECRET-[0-9]+", ruleType: "custom_secret" },
    ]);
    const client = new ReplayClient({ transport, batchSize: 10, redactionEngine: engine });
    const trace = client.startTrace();

    const resp = trace.recordModelResponse("claude-3-7-sonnet", {
      content: "done",
      toolCalls: [{ name: "ls" }],
      usage: { prompt_tokens: 5, completion_tokens: 3 },
      finishReason: "stop",
      latencyMs: 12,
      metadata: { note: "SECRET-42" },
    });
    const err = trace.recordError("RuntimeError", "boom", {
      traceback: "line 1",
      details: { api_key: "secret-value" },
    });

    await client.close();

    assert.equal(resp.event_type, "model_response");
    assert.equal(resp.metadata.note, "[REDACTED:custom_secret]");
    assert.equal(err.event_type, "error");
    if (err.payload.event_type === "error") {
      assert.equal(err.payload.details.api_key, "[REDACTED:secret_key]");
    }
    assert.equal(transport.batches[0]?.length, 2);
  });

  it("rejects batchSize less than 1", () => {
    assert.throws(() => new ReplayClient({ batchSize: 0 }), /batchSize/);
  });

  it("flushes and closes cleanly via Symbol.asyncDispose even when empty", async () => {
    const transport = new FakeTransport();
    const client = new ReplayClient({ transport, batchSize: 5 });
    await client.flush();
    await client[Symbol.asyncDispose]();
    assert.equal(transport.batches.length, 0);
    assert.equal(transport.closed, true);
  });
});

describe("HttpTransport", () => {
  it("posts batched events with Bearer token and skips empty batches", async () => {
    const calls: Array<{ url: string; init: RequestInit | undefined }> = [];
    const fetchFn = async (url: string, init?: RequestInit): Promise<Response> => {
      calls.push({ url, init });
      return new Response(JSON.stringify({ inserted: 1, skipped: 0 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    };

    const transport = new HttpTransport({
      baseUrl: "http://127.0.0.1:8742/",
      token: "test-token",
      fetchFn,
    });

    await transport.sendEvents([]);
    assert.equal(calls.length, 0);

    const client = new ReplayClient({ transport, batchSize: 1 });
    const trace = client.startTrace("trace-http");
    trace.recordToolCall("ls", { arguments: { path: "." } });
    await client.close();

    assert.equal(calls.length, 1);
    assert.equal(calls[0]?.url, "http://127.0.0.1:8742/v1/events");
    assert.equal(calls[0]?.init?.method, "POST");
    const headers = calls[0]?.init?.headers as Record<string, string>;
    assert.equal(headers.Authorization, "Bearer test-token");
    assert.equal(headers["Content-Type"], "application/json");
    const body = JSON.parse(String(calls[0]?.init?.body)) as { events: Event[] };
    assert.equal(body.events.length, 1);
    assert.equal(body.events[0]?.trace_id, "trace-http");
  });

  it("never throws when collector returns HTTP error or network fails", async () => {
    const failingStatusTransport = new HttpTransport({
      baseUrl: "http://127.0.0.1:8742",
      token: "bad-token",
      fetchFn: async () => new Response("unauthorized", { status: 401 }),
    });
    const rejectingTransport = new HttpTransport({
      baseUrl: "http://127.0.0.1:1",
      timeoutMs: 50,
      fetchFn: async () => {
        throw new Error("ECONNREFUSED");
      },
    });

    const client1 = new ReplayClient({ transport: failingStatusTransport, batchSize: 1 });
    client1.startTrace().recordError("RuntimeError", "status-fail");
    await assert.doesNotReject(async () => client1.close());

    const client2 = new ReplayClient({ transport: rejectingTransport, batchSize: 1 });
    client2.startTrace().recordError("RuntimeError", "network-fail");
    await assert.doesNotReject(async () => client2.close());
  });
});
