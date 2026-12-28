"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { deleteTrace, getTrace, listTraces, type EventItem, type TraceItem } from "@/lib/api";

const TOKEN_STORAGE_KEY = "replayos_token";

function summarizeEvent(ev: EventItem): string {
  const p = ev.payload;
  if (p.event_type === "model_call" && typeof p.model === "string") return p.model;
  if (p.event_type === "model_response" && typeof p.model === "string") return `${p.model} · response`;
  if (p.event_type === "tool_call" && typeof p.tool_name === "string") return `${p.tool_name}()`;
  if (p.event_type === "tool_result" && typeof p.tool_name === "string") {
    return `${p.tool_name} -> ${p.is_error ? "error" : "ok"}`;
  }
  if (p.event_type === "error" && typeof p.error_type === "string") return p.error_type;
  return "";
}

function canonicalize(value: unknown): string {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(canonicalize).join(",")}]`;
  const entries = Object.entries(value as Record<string, unknown>).sort(([a], [b]) =>
    a.localeCompare(b),
  );
  return `{${entries.map(([k, v]) => `${JSON.stringify(k)}:${canonicalize(v)}`).join(",")}}`;
}

interface LoopInfo {
  sequences: Set<number>;
  groups: { toolName: string; count: number; startSeq: number }[];
}

function detectLoops(events: EventItem[]): LoopInfo {
  const sequences = new Set<number>();
  const groups: { toolName: string; count: number; startSeq: number }[] = [];
  const toolEvents = events.filter((e) => e.event_type === "tool_call");
  let i = 0;
  while (i < toolEvents.length) {
    const toolName = String(toolEvents[i].payload.tool_name ?? "unknown");
    const key = `${toolName}:${canonicalize(toolEvents[i].payload.arguments ?? {})}`;
    let j = i + 1;
    while (j < toolEvents.length) {
      const nextName = String(toolEvents[j].payload.tool_name ?? "unknown");
      const nextKey = `${nextName}:${canonicalize(toolEvents[j].payload.arguments ?? {})}`;
      if (nextKey !== key) break;
      j += 1;
    }
    if (j - i >= 3) {
      for (let k = i; k < j; k += 1) sequences.add(toolEvents[k].sequence);
      groups.push({ toolName, count: j - i, startSeq: toolEvents[i].sequence });
    }
    i = j;
  }
  return { sequences, groups };
}

function DiffLineView({ diff }: { diff: string }) {
  const lines = diff.split(/\r?\n/);
  return (
    <div className="rounded border border-zinc-200 bg-zinc-50 text-xs font-mono overflow-x-auto py-1">
      {lines.map((line, idx) => {
        let cls = "text-zinc-800";
        if (line.startsWith("+++") || line.startsWith("---") || line.startsWith("diff --git")) {
          cls = "text-zinc-600 font-semibold bg-zinc-100";
        } else if (line.startsWith("@@")) {
          cls = "text-blue-700 bg-blue-50";
        } else if (line.startsWith("+")) {
          cls = "text-emerald-800 bg-emerald-50";
        } else if (line.startsWith("-")) {
          cls = "text-red-800 bg-red-50";
        }
        return (
          <div key={idx} className={`px-3 whitespace-pre ${cls}`}>
            {line || " "}
          </div>
        );
      })}
    </div>
  );
}

export default function DashboardPage() {
  const [token, setToken] = useState("");
  const [tokenInput, setTokenInput] = useState("");
  const [traces, setTraces] = useState<TraceItem[]>([]);
  const [selectedTrace, setSelectedTrace] = useState<TraceItem | null>(null);
  const [selectedSeq, setSelectedSeq] = useState<number>(0);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "completed" | "error">("all");
  const [replayMode, setReplayMode] = useState<"inspect" | "mock">("inspect");
  const [mockNotice, setMockNotice] = useState<string | null>(null);
  const [inspectorTab, setInspectorTab] = useState<"payload" | "diff">("payload");
  const [mobileDetail, setMobileDetail] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const loadTraces = useCallback(async (authToken: string) => {
    if (!authToken) return;
    setLoading(true);
    setError(null);
    try {
      const items = await listTraces(authToken);
      setTraces(items);
      if (items.length > 0) {
        const detail = await getTrace(items[0].trace_id, authToken);
        setSelectedTrace(detail);
        setSelectedSeq(detail.events[0]?.sequence ?? 0);
      } else {
        setSelectedTrace(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load traces.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const saved = window.sessionStorage.getItem(TOKEN_STORAGE_KEY) ?? "";
    if (saved) {
      setToken(saved);
      setTokenInput(saved);
      void loadTraces(saved);
    }
  }, [loadTraces]);

  const handleConnect = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = tokenInput.trim();
    window.sessionStorage.setItem(TOKEN_STORAGE_KEY, trimmed);
    setToken(trimmed);
    void loadTraces(trimmed);
  };

  const handleSelectTrace = async (traceId: string) => {
    setConfirmDelete(false);
    setMockNotice(null);
    setMobileDetail(true);
    setError(null);
    try {
      const detail = await getTrace(traceId, token);
      setSelectedTrace(detail);
      setSelectedSeq(detail.events[0]?.sequence ?? 0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load trace.");
    }
  };

  const handleDelete = async () => {
    if (!selectedTrace) return;
    try {
      await deleteTrace(selectedTrace.trace_id, token);
      setConfirmDelete(false);
      setMobileDetail(false);
      await loadTraces(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete trace.");
    }
  };

  const visibleTraces = traces.filter((t) => {
    if (statusFilter !== "all" && t.status !== statusFilter) return false;
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (t.name ?? "").toLowerCase().includes(q) || t.trace_id.toLowerCase().includes(q);
  });

  const activeEvent: EventItem | undefined =
    selectedTrace?.events.find((ev) => ev.sequence === selectedSeq) ?? selectedTrace?.events[0];

  const loopInfo = useMemo(
    () => (selectedTrace ? detectLoops(selectedTrace.events) : { sequences: new Set<number>(), groups: [] }),
    [selectedTrace],
  );
  const loopSeqs = loopInfo.sequences;

  const activeDiff =
    activeEvent && typeof activeEvent.metadata.git_diff === "string"
      ? activeEvent.metadata.git_diff
      : null;

  return (
    <div className="max-w-5xl mx-auto px-4 py-5 space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-zinc-200">
        <div className="flex items-center gap-3">
          <h1 className="text-base font-semibold text-zinc-900">ReplayOS</h1>
          <span className="text-xs px-2 py-0.5 rounded border border-zinc-200 text-zinc-600 font-mono">
            127.0.0.1:8742
          </span>
          <nav className="flex items-center gap-1 text-xs ml-1" aria-label="Primary">
            <Link href="/" className="px-2.5 py-1 rounded bg-zinc-100 font-medium text-zinc-900">
              Traces
            </Link>
            <Link href="/compare" className="px-2.5 py-1 rounded text-zinc-600 hover:text-zinc-900">
              Compare
            </Link>
          </nav>
        </div>
        <form onSubmit={handleConnect} className="flex items-center gap-2">
          <label htmlFor="token-input" className="sr-only">
            Collector token
          </label>
          <input
            id="token-input"
            type="password"
            value={tokenInput}
            onChange={(e) => setTokenInput(e.target.value)}
            placeholder="Paste .replayos/token"
            className="px-2.5 py-1.5 text-xs rounded border border-zinc-300 bg-white w-48 focus:outline-none focus:ring-2 focus:ring-blue-600"
          />
          <button
            type="submit"
            className="px-3 py-1.5 text-xs font-medium rounded bg-blue-600 text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-600"
          >
            {token ? "Refresh" : "Connect"}
          </button>
        </form>
      </header>

      {error && (
        <div className="p-3 rounded border border-red-300 bg-red-50 text-xs text-red-700">
          {error}
        </div>
      )}

      {!token ? (
        <div className="p-6 rounded border border-zinc-200 bg-zinc-50 text-sm text-zinc-600">
          Start <code className="font-mono text-zinc-900">uv run replayos serve</code> and paste the
          token from <code className="font-mono text-zinc-900">.replayos/token</code> to view traces.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-12 gap-4 items-start">
          <section
            className={`${mobileDetail ? "hidden md:block" : "block"} md:col-span-4 border border-zinc-200 rounded-md overflow-hidden bg-white`}
          >
            <div className="p-3 border-b border-zinc-200 space-y-2">
              <label htmlFor="trace-search" className="sr-only">
                Filter traces
              </label>
              <input
                id="trace-search"
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter traces..."
                className="w-full px-2.5 py-1.5 text-xs rounded border border-zinc-300 focus:outline-none focus:ring-2 focus:ring-blue-600"
              />
              <div className="flex gap-1 text-xs">
                {(["all", "completed", "error"] as const).map((status) => (
                  <button
                    key={status}
                    type="button"
                    onClick={() => setStatusFilter(status)}
                    className={`px-2 py-1 rounded capitalize ${
                      statusFilter === status
                        ? "bg-zinc-200 font-medium text-zinc-900"
                        : "text-zinc-600 hover:text-zinc-900"
                    }`}
                  >
                    {status}
                  </button>
                ))}
              </div>
            </div>

            {loading ? (
              <p className="p-4 text-xs text-zinc-500">Loading traces...</p>
            ) : visibleTraces.length === 0 ? (
              <p className="p-4 text-xs text-zinc-500">No traces found.</p>
            ) : (
              <ul className="divide-y divide-zinc-200">
                {visibleTraces.map((trace) => {
                  const active = selectedTrace?.trace_id === trace.trace_id;
                  return (
                    <li key={trace.trace_id}>
                      <button
                        type="button"
                        onClick={() => void handleSelectTrace(trace.trace_id)}
                        className={`w-full text-left px-3 py-2.5 text-xs focus:outline-none focus:ring-2 focus:ring-inset focus:ring-blue-600 ${
                          active ? "bg-zinc-100" : "hover:bg-zinc-50"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium truncate">
                            {trace.name ?? trace.trace_id}
                          </span>
                          <span
                            className={
                              trace.status === "error" ? "text-red-600" : "text-emerald-700"
                            }
                          >
                            {trace.status}
                          </span>
                        </div>
                        <div className="mt-1 text-zinc-500 font-mono truncate">{trace.trace_id}</div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          <section
            className={`${mobileDetail ? "block" : "hidden md:block"} md:col-span-8 border border-zinc-200 rounded-md p-4 bg-white space-y-4 min-w-0`}
          >
            <button
              type="button"
              onClick={() => setMobileDetail(false)}
              className="md:hidden text-xs text-blue-600 hover:underline"
            >
              ← Back to traces
            </button>

            {!selectedTrace ? (
              <p className="text-xs text-zinc-500">Select a trace to inspect its events.</p>
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-2 pb-3 border-b border-zinc-200">
                  <div className="min-w-0">
                    <h2 className="text-base font-semibold truncate">
                      {selectedTrace.name ?? selectedTrace.trace_id}
                    </h2>
                    <p className="text-xs text-zinc-500 font-mono break-all">
                      {selectedTrace.trace_id} · {selectedTrace.events.length} events
                    </p>
                  </div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <label htmlFor="replay-mode" className="text-xs text-zinc-600">
                      Mode
                    </label>
                    <select
                      id="replay-mode"
                      value={replayMode}
                      onChange={(e) => {
                        setReplayMode(e.target.value as "inspect" | "mock");
                        setMockNotice(null);
                      }}
                      className="text-xs px-2 py-1.5 rounded border border-zinc-300 bg-white focus:outline-none focus:ring-2 focus:ring-blue-600"
                    >
                      <option value="inspect">Inspect (read-only)</option>
                      <option value="mock">Mock replay</option>
                    </select>
                    {replayMode === "mock" && (
                      <button
                        type="button"
                        onClick={() => {
                          const calls = selectedTrace.events.filter(
                            (ev) => ev.event_type === "tool_call",
                          ).length;
                          setMockNotice(
                            `Mock replay checked ${calls} recorded tool call(s). No real tools executed.`,
                          );
                        }}
                        className="px-2.5 py-1.5 text-xs rounded bg-blue-600 text-white font-medium hover:bg-blue-700"
                      >
                        Run mock
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => setConfirmDelete(true)}
                      className="px-2.5 py-1.5 text-xs rounded border border-zinc-300 text-red-600 hover:bg-red-50"
                    >
                      Delete
                    </button>
                  </div>
                </div>

                {mockNotice && (
                  <div className="p-2.5 rounded border border-zinc-200 bg-zinc-50 text-xs text-zinc-700">
                    {mockNotice}
                  </div>
                )}

                {confirmDelete && (
                  <div className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded border border-red-300 bg-red-50 text-xs">
                    <span>Delete this trace and its recorded events?</span>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => setConfirmDelete(false)}
                        className="px-2 py-1 rounded border border-zinc-300 bg-white"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDelete()}
                        className="px-2 py-1 rounded bg-red-600 text-white font-medium"
                      >
                        Confirm delete
                      </button>
                    </div>
                  </div>
                )}

                {loopInfo.groups.length > 0 && (
                  <div className="p-2.5 rounded border border-amber-300 bg-amber-50 text-xs text-amber-900 space-y-0.5">
                    {loopInfo.groups.map((g) => (
                      <div key={g.startSeq}>
                        Loop detected: <span className="font-mono font-medium">{g.toolName}()</span>{" "}
                        repeated {g.count}× starting at <span className="font-mono">#{g.startSeq}</span>.
                      </div>
                    ))}
                  </div>
                )}

                <div className="space-y-1.5">
                  {selectedTrace.events.map((ev) => {
                    const summary = summarizeEvent(ev);
                    const isLoop = loopSeqs.has(ev.sequence);
                    return (
                      <button
                        key={ev.event_id}
                        type="button"
                        onClick={() => setSelectedSeq(ev.sequence)}
                        className={`w-full text-left px-3 py-2 rounded border text-xs flex items-center justify-between gap-2 ${
                          activeEvent?.sequence === ev.sequence
                            ? "border-blue-600 bg-blue-50/40"
                            : "border-zinc-200 hover:bg-zinc-50"
                        }`}
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="font-mono text-zinc-500 shrink-0">#{ev.sequence}</span>
                          <span className="font-medium shrink-0">{ev.event_type ?? "event"}</span>
                          {summary && (
                            <span className="font-mono text-zinc-600 truncate">{summary}</span>
                          )}
                        </div>
                        <div className="flex items-center gap-2 shrink-0 font-mono text-zinc-500">
                          {isLoop && (
                            <span className="px-1.5 py-0.5 rounded border border-amber-300 bg-amber-50 text-amber-800">
                              loop
                            </span>
                          )}
                          {ev.truncated && (
                            <span className="px-1.5 py-0.5 rounded border border-zinc-300 text-zinc-700">
                              truncated
                            </span>
                          )}
                          <span>{ev.timestamp}</span>
                        </div>
                      </button>
                    );
                  })}
                </div>

                {activeEvent && (
                  <div className="pt-3 border-t border-zinc-200 space-y-2">
                    <div className="flex items-center gap-2 text-xs">
                      <button
                        type="button"
                        onClick={() => setInspectorTab("payload")}
                        className={`px-2 py-1 rounded ${
                          inspectorTab === "payload"
                            ? "bg-zinc-200 font-medium text-zinc-900"
                            : "text-zinc-600 hover:text-zinc-900"
                        }`}
                      >
                        Payload
                      </button>
                      <button
                        type="button"
                        onClick={() => setInspectorTab("diff")}
                        className={`px-2 py-1 rounded ${
                          inspectorTab === "diff"
                            ? "bg-zinc-200 font-medium text-zinc-900"
                            : "text-zinc-600 hover:text-zinc-900"
                        }`}
                      >
                        Git diff
                      </button>
                    </div>
                    {inspectorTab === "payload" ? (
                      <pre className="p-3 rounded border border-zinc-200 bg-zinc-50 text-xs font-mono overflow-x-auto whitespace-pre-wrap break-words">
                        {JSON.stringify(activeEvent, null, 2)}
                      </pre>
                    ) : activeDiff ? (
                      <DiffLineView diff={activeDiff} />
                    ) : (
                      <pre className="p-3 rounded border border-zinc-200 bg-zinc-50 text-xs font-mono">
                        No git diff attached to this event.
                      </pre>
                    )}
                  </div>
                )}
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
