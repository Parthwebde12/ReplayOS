/**
 * ReplayClient, TraceRecorder, and failure-safe HTTP transport for ReplayOS.
 */

import { randomUUID } from "node:crypto";

import { RedactionEngine, redactEvent } from "./redaction.js";
import {
  CURRENT_SCHEMA_VERSION,
  type ErrorOptions,
  type Event,
  type EventBatchRequest,
  type EventPayload,
  type ModelCallOptions,
  type ModelResponseOptions,
  type RecordEventOptions,
  type ToolCallOptions,
  type ToolResultOptions,
} from "./types.js";

const DEFAULT_BASE_URL = "http://127.0.0.1:8742";
const DEFAULT_BATCH_SIZE = 20;
const DEFAULT_TIMEOUT_MS = 5000;

/** Minimal fetch signature supported by `HttpTransport`. */
export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

/** Transport interface for sending batches of ReplayOS events. */
export interface Transport {
  sendEvents(events: readonly Event[]): Promise<void>;
  close?(): Promise<void> | void;
}

/** Configuration options for `HttpTransport`. */
export interface HttpTransportOptions {
  baseUrl?: string;
  token?: string;
  timeoutMs?: number;
  fetchFn?: FetchLike;
}

/** Failure-safe HTTP transport posting event batches to the ReplayOS collector. */
export class HttpTransport implements Transport {
  private readonly endpointUrl: string;
  private readonly headers: Record<string, string>;
  private readonly timeoutMs: number;
  private readonly fetchFn: FetchLike;

  constructor(options: HttpTransportOptions = {}) {
    const baseUrl = (options.baseUrl ?? DEFAULT_BASE_URL).replace(/\/+$/, "");
    this.endpointUrl = `${baseUrl}/v1/events`;
    this.headers = { "Content-Type": "application/json" };
    if (options.token) {
      this.headers.Authorization = `Bearer ${options.token}`;
    }
    this.timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
    this.fetchFn =
      options.fetchFn ?? ((input, init) => globalThis.fetch(input, init));
  }

  async sendEvents(events: readonly Event[]): Promise<void> {
    if (events.length === 0) {
      return;
    }

    const body: EventBatchRequest = { events: [...events] };
    const init: RequestInit = {
      method: "POST",
      headers: this.headers,
      body: JSON.stringify(body),
    };
    if (this.timeoutMs > 0) {
      init.signal = AbortSignal.timeout(this.timeoutMs);
    }

    try {
      const response = await this.fetchFn(this.endpointUrl, init);
      if (!response.ok) {
        console.warn(
          `ReplayOS transport failed (HTTP ${response.status}); ${events.length} event(s) dropped`,
        );
      }
    } catch (err) {
      const errName = err instanceof Error ? err.name : "Error";
      console.warn(
        `ReplayOS transport failed (${errName}); ${events.length} event(s) dropped`,
      );
    }
  }

  async close(): Promise<void> {
    // No persistent resources to release for standard fetch transport.
  }
}

/** Configuration options for `ReplayClient`. */
export interface ReplayClientOptions {
  transport?: Transport;
  baseUrl?: string;
  token?: string;
  batchSize?: number;
  timeoutMs?: number;
  redactionEngine?: RedactionEngine;
  fetchFn?: FetchLike;
}

/** Records ordered events for a single trace execution. */
export class TraceRecorder {
  readonly traceId: string;
  private readonly client: ReplayClient;
  private sequence = 0;

  constructor(client: ReplayClient, traceId: string) {
    this.client = client;
    this.traceId = traceId;
  }

  /** Create, redact, and enqueue a canonical ReplayOS event for this trace. */
  record(payload: EventPayload, options: RecordEventOptions = {}): Event {
    const event: Event = {
      schema_version: CURRENT_SCHEMA_VERSION,
      event_id: randomUUID(),
      trace_id: this.traceId,
      span_id: options.spanId ?? randomUUID(),
      parent_span_id: options.parentSpanId ?? null,
      sequence: this.sequence++,
      timestamp: new Date().toISOString(),
      event_type: payload.event_type,
      payload,
      truncated: false,
      original_size_bytes: null,
      metadata: options.metadata ?? {},
    };
    return this.client._enqueue(event);
  }

  /** Record a `model_call` event. */
  recordModelCall(
    model: string,
    messages: Record<string, unknown>[],
    options: ModelCallOptions = {},
  ): Event {
    return this.record(
      {
        event_type: "model_call",
        model,
        messages,
        parameters: options.parameters ?? {},
      },
      options,
    );
  }

  /** Record a `model_response` event. */
  recordModelResponse(model: string, options: ModelResponseOptions = {}): Event {
    return this.record(
      {
        event_type: "model_response",
        model,
        content: options.content ?? null,
        tool_calls: options.toolCalls ?? [],
        usage: options.usage ?? {},
        finish_reason: options.finishReason ?? null,
        latency_ms: options.latencyMs ?? null,
      },
      options,
    );
  }

  /** Record a `tool_call` event. */
  recordToolCall(toolName: string, options: ToolCallOptions = {}): Event {
    return this.record(
      {
        event_type: "tool_call",
        tool_name: toolName,
        arguments: options.arguments ?? {},
      },
      options,
    );
  }

  /** Record a `tool_result` event. */
  recordToolResult(toolName: string, options: ToolResultOptions = {}): Event {
    return this.record(
      {
        event_type: "tool_result",
        tool_name: toolName,
        output: options.output ?? null,
        is_error: options.isError ?? false,
        duration_ms: options.durationMs ?? null,
      },
      options,
    );
  }

  /** Record an `error` event. */
  recordError(
    errorType: string,
    message: string,
    options: ErrorOptions = {},
  ): Event {
    return this.record(
      {
        event_type: "error",
        error_type: errorType,
        message,
        traceback: options.traceback ?? null,
        details: options.details ?? {},
      },
      options,
    );
  }
}

/** Client for recording, redacting, and batching agent execution events to ReplayOS. */
export class ReplayClient {
  private readonly transport: Transport;
  private readonly batchSize: number;
  private readonly redactionEngine: RedactionEngine;
  private buffer: Event[] = [];
  private flushChain: Promise<void> = Promise.resolve();

  constructor(options: ReplayClientOptions = {}) {
    const batchSize = options.batchSize ?? DEFAULT_BATCH_SIZE;
    if (!Number.isInteger(batchSize) || batchSize < 1) {
      throw new RangeError("batchSize must be an integer >= 1");
    }
    this.batchSize = batchSize;
    this.transport =
      options.transport ??
      new HttpTransport({
        baseUrl: options.baseUrl,
        token: options.token,
        timeoutMs: options.timeoutMs,
        fetchFn: options.fetchFn,
      });
    this.redactionEngine = options.redactionEngine ?? new RedactionEngine();
  }

  /** Start recording a new trace. */
  startTrace(traceId?: string): TraceRecorder {
    return new TraceRecorder(this, traceId ?? randomUUID());
  }

  /** @internal Redact and enqueue an event, triggering an async flush when batchSize is reached. */
  _enqueue(event: Event): Event {
    const redacted = redactEvent(event, this.redactionEngine);
    this.buffer.push(redacted);
    if (this.buffer.length >= this.batchSize) {
      void this.flush().catch(() => undefined);
    }
    return redacted;
  }

  /** Flush buffered events sequentially through the configured transport. */
  async flush(): Promise<void> {
    const batch = this.buffer;
    this.buffer = [];
    const next = this.flushChain.then(async () => {
      if (batch.length === 0) {
        return;
      }
      await this.transport.sendEvents(batch);
    });
    this.flushChain = next.catch(() => undefined);
    await next;
  }

  /** Flush remaining events and close the transport. */
  async close(): Promise<void> {
    await this.flush();
    await this.transport.close?.();
  }

  /** Support `await using client = new ReplayClient(...)` in Node 22+. */
  async [Symbol.asyncDispose](): Promise<void> {
    await this.close();
  }
}
