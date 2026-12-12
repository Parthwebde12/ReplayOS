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
