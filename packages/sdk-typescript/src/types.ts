/**
 * Canonical ReplayOS trace and event types matching `packages/core` Pydantic models.
 *
 * Wire-format property names use `snake_case` to match the JSON schema accepted
 * by the ReplayOS collector (`extra="forbid"`).
 */

/** Supported canonical trace schema version (`core.events.CURRENT_SCHEMA_VERSION`). */
export const CURRENT_SCHEMA_VERSION = 1 as const;

/** All supported ReplayOS event payload discriminators. */
export const EVENT_TYPES = [
  "model_call",
  "model_response",
  "tool_call",
  "tool_result",
  "error",
] as const;

/** Discriminator string for ReplayOS event payloads (`core.events.EventType`). */
export type EventType = (typeof EVENT_TYPES)[number];

/** Execution status values for a trace (`core.trace.TraceStatus`). */
export type TraceStatus = "running" | "completed" | "error";

/** Payload recorded when an agent sends a request to a model. */
export interface ModelCallPayload {
  event_type: "model_call";
  model: string;
  messages: Record<string, unknown>[];
  parameters: Record<string, unknown>;
}

/** Payload recorded when a model returns a response. */
export interface ModelResponsePayload {
  event_type: "model_response";
  model: string;
  content: unknown;
  tool_calls: Record<string, unknown>[];
  usage: Record<string, number>;
  finish_reason: string | null;
  latency_ms: number | null;
}

/** Payload recorded when an agent invokes a tool. */
export interface ToolCallPayload {
  event_type: "tool_call";
  tool_name: string;
  arguments: Record<string, unknown>;
}

/** Payload recorded when a tool returns a result or error. */
export interface ToolResultPayload {
  event_type: "tool_result";
  tool_name: string;
  output: unknown;
  is_error: boolean;
  duration_ms: number | null;
}

/** Payload recorded when an unhandled or agent-level error occurs. */
export interface ErrorPayload {
  event_type: "error";
  error_type: string;
  message: string;
  traceback: string | null;
  details: Record<string, unknown>;
}

/** Discriminated union of all canonical event payloads (`core.events.EventPayload`). */
export type EventPayload =
  | ModelCallPayload
  | ModelResponsePayload
  | ToolCallPayload
  | ToolResultPayload
  | ErrorPayload;

/** Canonical trace event envelope shared across SDK, collector, and storage (`core.events.Event`). */
export interface Event {
  schema_version: number;
  event_id: string;
  trace_id: string;
  span_id: string;
  parent_span_id: string | null;
  sequence: number;
  /** ISO-8601 UTC timestamp string. */
  timestamp: string;
  event_type: EventType | null;
  payload: EventPayload;
  truncated: boolean;
  original_size_bytes: number | null;
  metadata: Record<string, unknown>;
}

/** Recorded execution trace containing ordered events (`core.trace.Trace`). */
export interface Trace {
  schema_version: number;
  trace_id: string;
  name: string | null;
  agent_name: string | null;
  /** ISO-8601 UTC timestamp string. */
  started_at: string;
  /** ISO-8601 UTC timestamp string, or null while running. */
  ended_at: string | null;
  status: TraceStatus;
  metadata: Record<string, unknown>;
  events: Event[];
}

/** Batch wrapper accepted by `POST /v1/events`. */
export interface EventBatchRequest {
  events: Event[];
}

/** Result summary returned by `POST /v1/events`. */
export interface IngestResponse {
  inserted: number;
  skipped: number;
}

/** Common optional span and metadata fields for SDK recording helpers. */
export interface RecordEventOptions {
  spanId?: string;
  parentSpanId?: string | null;
  metadata?: Record<string, unknown>;
}

/** Optional fields for `recordModelCall`. */
export interface ModelCallOptions extends RecordEventOptions {
  parameters?: Record<string, unknown>;
}

/** Optional fields for `recordModelResponse`. */
export interface ModelResponseOptions extends RecordEventOptions {
  content?: unknown;
  toolCalls?: Record<string, unknown>[];
  usage?: Record<string, number>;
  finishReason?: string | null;
  latencyMs?: number | null;
}

/** Optional fields for `recordToolCall`. */
export interface ToolCallOptions extends RecordEventOptions {
  arguments?: Record<string, unknown>;
}

/** Optional fields for `recordToolResult`. */
export interface ToolResultOptions extends RecordEventOptions {
  output?: unknown;
  isError?: boolean;
  durationMs?: number | null;
}

/** Optional fields for `recordError`. */
export interface ErrorOptions extends RecordEventOptions {
  traceback?: string | null;
  details?: Record<string, unknown>;
}
