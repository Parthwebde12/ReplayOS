/**
 * ReplayOS TypeScript SDK public entry point.
 */

export {
  HttpTransport,
  ReplayClient,
  TraceRecorder,
  type FetchLike,
  type HttpTransportOptions,
  type ReplayClientOptions,
  type Transport,
} from "./client.js";
export {
  InvalidRedactionPatternError,
  RedactionEngine,
  RegexRedactionRule,
  InlineKeySecretRule,
  classifySecretKey,
  compileCustomRule,
  defaultRules,
  formatRedacted,
  isRedactedPlaceholder,
  redactEvent,
  type CustomPattern,
  type RedactionRule,
} from "./redaction.js";
export {
  CURRENT_SCHEMA_VERSION,
  EVENT_TYPES,
  type ErrorOptions,
  type ErrorPayload,
  type Event,
  type EventBatchRequest,
  type EventPayload,
  type EventType,
  type IngestResponse,
  type ModelCallOptions,
  type ModelCallPayload,
  type ModelResponseOptions,
  type ModelResponsePayload,
  type RecordEventOptions,
  type ToolCallOptions,
  type ToolCallPayload,
  type ToolResultOptions,
  type ToolResultPayload,
  type Trace,
  type TraceStatus,
} from "./types.js";
