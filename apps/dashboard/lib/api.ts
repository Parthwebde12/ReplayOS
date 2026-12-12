export interface EventItem {
  schema_version: number;
  event_id: string;
  trace_id: string;
  span_id: string;
  parent_span_id: string | null;
  sequence: number;
  timestamp: string;
  event_type: string | null;
  payload: Record<string, unknown>;
  truncated: boolean;
  original_size_bytes: number | null;
  metadata: Record<string, unknown>;
}

export interface TraceItem {
  schema_version: number;
  trace_id: string;
  name: string | null;
  agent_name: string | null;
  started_at: string;
  ended_at: string | null;
  status: "running" | "completed" | "error";
  metadata: Record<string, unknown>;
  events: EventItem[];
}

export interface ToolCallRecordResponse {
  sequence: number;
  tool_name: string;
  normalized_args: string;
  arguments: Record<string, unknown>;
  output: unknown;
  is_error: boolean;
}

export interface AlignedBlockResponse {
  op: "equal" | "insert" | "delete" | "modify";
  left: ToolCallRecordResponse[];
  right: ToolCallRecordResponse[];
}

export interface ToolDiffResponse {
  op: "equal" | "insert" | "delete" | "modify";
  tool_name: string;
  left_output: unknown;
  right_output: unknown;
  left_error: boolean;
  right_error: boolean;
  output_changed: boolean;
  error_changed: boolean;
}

export interface CompareResultResponse {
  left_trace_id: string;
  right_trace_id: string;
  blocks: AlignedBlockResponse[];
  diffs: ToolDiffResponse[];
  has_differences: boolean;
}

const API_BASE = process.env.NEXT_PUBLIC_REPLAYOS_API_URL ?? "http://127.0.0.1:8742";

async function request<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed (${res.status})`);
  }
  return (await res.json()) as T;
}

export function listTraces(token: string): Promise<TraceItem[]> {
  return request<TraceItem[]>("/v1/traces?limit=50", token);
}

export function getTrace(traceId: string, token: string): Promise<TraceItem> {
  return request<TraceItem>(`/v1/traces/${encodeURIComponent(traceId)}`, token);
}

export function deleteTrace(traceId: string, token: string): Promise<{ deleted: boolean }> {
  return request<{ deleted: boolean }>(`/v1/traces/${encodeURIComponent(traceId)}`, token, {
    method: "DELETE",
  });
}

export interface CompareCall {
  sequence: number;
  tool_name: string;
  normalized_args: string;
  output: unknown;
  is_error: boolean;
}

export interface CompareBlock {
  op: "equal" | "insert" | "delete" | "modify";
  left: CompareCall[];
  right: CompareCall[];
}

export interface CompareResponse {
  left_trace_id: string;
  right_trace_id: string;
  has_differences: boolean;
  blocks: CompareBlock[];
}

export function compareTraces(
  leftId: string,
  rightId: string,
  token: string,
): Promise<CompareResponse> {
  const params = new URLSearchParams({ left: leftId, right: rightId });
  return request<CompareResponse>(`/v1/compare?${params.toString()}`, token);
}
