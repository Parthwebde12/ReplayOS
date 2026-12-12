"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { deleteTrace, getTrace, listTraces, type EventItem, type TraceItem } from "@/lib/api";

const TOKEN_STORAGE_KEY = "replayos_token";

export default function DashboardPage() {
  const [token, setToken] = useState("");
  const [tokenInput, setTokenInput] = useState("");
  const [traces, setTraces] = useState<TraceItem[]>([]);
  const [selectedTrace, setSelectedTrace] = useState<TraceItem | null>(null);
  const [selectedSeq, setSelectedSeq] = useState<number>(0);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "completed" | "error">("all");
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

  return (
    <div className="max-w-5xl mx-auto px-4 py-5 space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-zinc-200">
        <div className="flex items-center gap-2">
          <h1 className="text-base font-semibold">
            <Link href="/compare" className="text-zinc-900 hover:text-blue-600">
              ReplayOS
            </Link>
          </h1>
          <Link
            href="/compare"
            className="text-xs px-2 py-0.5 rounded border border-zinc-200 text-zinc-600 hover:bg-zinc-100"
          >
            Compare
          </Link>
          <span className="text-xs px-2 py-0.5 rounded border border-zinc-200 text-zinc-600 font-mono">
            127.0.0.1:8742
          </span>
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
            className="px-2.5 py-1.5 text-xs rounded border border-zinc-300 bg-white w-52 focus:outline-none focus:ring-2 focus:ring-blue-600"
          />
          <button
            type="submit"
            className="px-3 py-1.5 text-xs font-medium rounded bg-blue-600 text-white hover:bg-blue-700"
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
          <section className="md:col-span-4 border border-zinc-200 rounded-md overflow-hidden bg-white">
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
                        className={`w-full text-left px-3 py-2.5 text-xs ${
                          active ? "bg-zinc-100" : "hover:bg-zinc-50"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium truncate">{trace.name ?? trace.trace_id}</span>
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

          <section className="md:col-span-8 border border-zinc-200 rounded-md p-4 bg-white space-y-4">
            {!selectedTrace ? (
              <p className="text-xs text-zinc-500">Select a trace to inspect its events.</p>
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-2 pb-3 border-b border-zinc-200">
                  <div>
                    <h2 className="text-base font-semibold">
                      {selectedTrace.name ?? selectedTrace.trace_id}
                    </h2>
                    <p className="text-xs text-zinc-500 font-mono">
                      {selectedTrace.trace_id} · {selectedTrace.events.length} events
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setConfirmDelete(true)}
                    className="px-2.5 py-1.5 text-xs rounded border border-zinc-300 text-red-600 hover:bg-red-50"
                  >
                    Delete
                  </button>
                </div>

                {confirmDelete && (
                  <div className="flex items-center justify-between gap-2 p-2.5 rounded border border-red-300 bg-red-50 text-xs">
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

                <div className="space-y-1.5">
                  {selectedTrace.events.map((ev) => (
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
                      <span className="font-mono">
                        #{ev.sequence} {ev.event_type ?? "event"}
                      </span>
                      <span className="text-zinc-500 font-mono">{ev.timestamp}</span>
                    </button>
                  ))}
                </div>

                {activeEvent && (
                  <div className="pt-3 border-t border-zinc-200 space-y-2">
                    <div className="text-xs font-medium">Event payload</div>
                    <pre className="p-3 rounded border border-zinc-200 bg-zinc-50 text-xs font-mono overflow-x-auto whitespace-pre-wrap break-words">
                      {JSON.stringify(activeEvent, null, 2)}
                    </pre>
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
