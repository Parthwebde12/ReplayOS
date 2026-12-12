"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlignedBlockResponse,
  CompareResultResponse,
  compareTraces,
  deleteTrace,
  listTraces,
  type TraceItem,
} from "@/lib/api";

const TOKEN_STORAGE_KEY = "replayos_token";

const OP_STYLE: Record<AlignedBlockResponse["op"], string> = {
  equal: "bg-zinc-50 border-zinc-200 text-zinc-700",
  insert: "bg-emerald-50 border-emerald-200 text-emerald-900",
  delete: "bg-red-50 border-red-200 text-red-900",
  modify: "bg-amber-50 border-amber-200 text-amber-900",
};

const OP_LABEL: Record<AlignedBlockResponse["op"], string> = {
  equal: "Equal",
  insert: "Only in right",
  delete: "Only in left",
  modify: "Modified",
};

export default function ComparePage() {
  const [token, setToken] = useState("");
  const [tokenInput, setTokenInput] = useState("");
  const [traces, setTraces] = useState<TraceItem[]>([]);
  const [leftId, setLeftId] = useState("");
  const [rightId, setRightId] = useState("");
  const [result, setResult] = useState<CompareResultResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadTraces = useCallback(async (authToken: string) => {
    if (!authToken) return;
    setLoading(true);
    setError(null);
    try {
      const items = await listTraces(authToken);
      setTraces(items);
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

  const handleCompare = async () => {
    if (!leftId || !rightId || !token) return;
    if (leftId === rightId) {
      setError("Pick two different traces to compare.");
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const res = await compareTraces(leftId, rightId, token);
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comparison failed.");
    } finally {
      setLoading(false);
    }
  };

  const selectedLeft = useMemo(
    () => traces.find((t) => t.trace_id === leftId),
    [traces, leftId],
  );
  const selectedRight = useMemo(
    () => traces.find((t) => t.trace_id === rightId),
    [traces, rightId],
  );

  const handleDelete = async (traceId: string) => {
    if (!token) return;
    try {
      await deleteTrace(traceId, token);
      setError(null);
      if (leftId === traceId) setLeftId("");
      if (rightId === traceId) setRightId("");
      await loadTraces(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete trace.");
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 py-5 space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-zinc-200">
        <div className="flex items-center gap-2">
          <h1 className="text-base font-semibold">ReplayOS — Compare</h1>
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
          token from <code className="font-mono text-zinc-900">.replayos/token</code> to compare
          traces.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-12 gap-4 items-start">
          <section className="md:col-span-4 border border-zinc-200 rounded-md overflow-hidden bg-white">
            <div className="p-3 border-b border-zinc-200 space-y-2">
              <label className="sr-only">Traces</label>
              {loading ? (
                <p className="p-4 text-xs text-zinc-500">Loading traces...</p>
              ) : traces.length === 0 ? (
                <p className="p-4 text-xs text-zinc-500">No traces found.</p>
              ) : (
                <div className="space-y-1">
                  {traces.map((trace) => (
                    <label key={trace.trace_id} className="flex items-center gap-2 cursor-pointer select-none">
                      <input
                        type="radio"
                        name="compare-side"
                        value={trace.trace_id}
                        checked={leftId === trace.trace_id || rightId === trace.trace_id}
                        onChange={(e) => {
                          if (rightId === e.target.value) {
                            setLeftId(e.target.value);
                            setRightId("");
                          } else if (leftId === e.target.value) {
                            setRightId(e.target.value);
                            setLeftId("");
                          } else if (!leftId) {
                            setLeftId(e.target.value);
                          } else if (!rightId) {
                            setRightId(e.target.value);
                          } else {
                            setLeftId(e.target.value);
                            setRightId("");
                          }
                          setResult(null);
                          setError(null);
                        }}
                        className="w-4 h-4 rounded text-blue-600 focus:ring-blue-500"
                      />
                      <span className="text-xs truncate">
                        {trace.name ?? trace.trace_id}
                      </span>
                      <span className="ml-auto text-[10px] font-mono text-zinc-500">
                        {trace.trace_id.slice(0, 8)}…{" "}
                        {trace.status === "error" ? (
                          <span className="text-red-600">{trace.status}</span>
                        ) : (
                          <span className="text-emerald-700">{trace.status}</span>
                        )}
                      </span>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          void handleDelete(trace.trace_id);
                        }}
                        className="p-1 rounded hover:bg-zinc-100 text-zinc-400 hover:text-zinc-700"
                        aria-label="Delete trace"
                      >
                        ×
                      </button>
                    </label>
                  ))}
                </div>
              )}
            </div>
          </section>

          <section className="md:col-span-8 border border-zinc-200 rounded-md p-4 bg-white space-y-4">
            {!selectedLeft || !selectedRight ? (
              <p className="text-xs text-zinc-500">
                Select two traces (left and right) to compare them.
              </p>
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-2 pb-3 border-b border-zinc-200">
                  <div>
                    <h2 className="text-sm font-semibold">
                      {selectedLeft.name ?? selectedLeft.trace_id} vs{" "}
                      {selectedRight.name ?? selectedRight.trace_id}
                    </h2>
                    <p className="text-xs text-zinc-500 font-mono">
                      {selectedLeft.trace_id.slice(0, 8)}… vs{" "}
                      {selectedRight.trace_id.slice(0, 8)}…
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={handleCompare}
                    disabled={loading}
                    className="px-2.5 py-1.5 text-xs rounded border border-zinc-300 bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {loading ? "Comparing…" : "Compare"}
                  </button>
                </div>

                {loading && result === null && (
                  <p className="p-3 text-xs text-zinc-500">Comparing traces…</p>
                )}
                {result && (
                  <>
                    <div className="flex items-center gap-2 text-xs font-medium mb-2">
                      <span className="px-2 py-0.5 rounded bg-zinc-50 border-zinc-200 text-zinc-700">
                        Equal
                      </span>
                      <span className="px-2 py-0.5 rounded bg-emerald-50 border-emerald-200 text-emerald-900">
                        Added
                      </span>
                      <span className="px-2 py-0.5 rounded bg-red-50 border-red-200 text-red-900">
                        Removed
                      </span>
                      <span className="px-2 py-0.5 rounded bg-amber-50 border-amber-200 text-amber-900">
                        Modified
                      </span>
                      {result.has_differences ? (
                        <span className="ml-auto text-red-600 font-semibold">
                          Differences found
                        </span>
                      ) : (
                        <span className="ml-auto text-emerald-700 font-semibold">
                          Identical
                        </span>
                      )}
                    </div>
                    <div className="overflow-x-auto border border-zinc-200 rounded-md">
                      <table className="w-full text-xs border-collapse">
                        <thead>
                          <tr>
                            <th className="w-1/3 text-left border-b border-zinc-200 p-2 bg-zinc-100">
                              {selectedLeft.name ?? selectedLeft.trace_id}
                            </th>
                            <th className="w-1/3 text-left border-b border-zinc-200 p-2 bg-zinc-100">
                              {selectedRight.name ?? selectedRight.trace_id}
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {result.blocks.map((block, bi) => (
                            <tr key={bi} className={OP_STYLE[block.op]}>
                              <td className="border-b border-zinc-200 p-2">
                                {block.left.map((call, ci) => (
                                  <div key={ci} className="mb-2 last:mb-0">
                                    <div className="flex items-center gap-1 text-[10px] font-mono mb-1 text-zinc-500">
                                      <span>#{call.sequence}</span>
                                      <span className="text-zinc-400">·</span>
                                      <span>{call.tool_name}</span>
                                    </div>
                                    <pre className="p-1.5 rounded border text-[10px] font-mono overflow-x-auto whitespace-pre-wrap break-words bg-zinc-900/10">
                                      {JSON.stringify(call.arguments, null, 2)}
                                    </pre>
                                    {call.is_error ? (
                                      <div className="mt-1 text-[10px] font-medium text-red-700 bg-red-50/50 p-1 rounded">
                                        Error recorded
                                      </div>
                                    ) : null}
                                  </div>
                                ))}
                              </td>
                              <td className="border-b border-zinc-200 p-2">
                                {block.right.map((call, ci) => (
                                  <div key={ci} className="mb-2 last:mb-0">
                                    <div className="flex items-center gap-1 text-[10px] font-mono mb-1 text-zinc-500">
                                      <span>#{call.sequence}</span>
                                      <span className="text-zinc-400">·</span>
                                      <span>{call.tool_name}</span>
                                    </div>
                                    <pre className="p-1.5 rounded border text-[10px] font-mono overflow-x-auto whitespace-pre-wrap break-words bg-zinc-900/10">
                                      {JSON.stringify(call.arguments, null, 2)}
                                    </pre>
                                    {call.is_error ? (
                                      <div className="mt-1 text-[10px] font-medium text-red-700 bg-red-50/50 p-1 rounded">
                                        Error recorded
                                      </div>
                                    ) : null}
                                  </div>
                                ))}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    {result.diffs.length > 0 && (
                      <div className="mt-4 border border-zinc-200 rounded-md overflow-hidden">
                        <div className="px-3 py-2 border-b border-zinc-200 bg-zinc-50 text-xs font-semibold">
                          Output / error changes
                        </div>
                        <div className="space-y-1">
                          {result.diffs.map((diff, di) => (
                            <div key={di} className={`p-2 border-b border-zinc-100 last:border-0 text-xs ${diff.op === "equal" ? "bg-zinc-50" : "bg-white"}`}>
                              <div className="flex items-center justify-between gap-2 mb-1">
                                <span className="font-mono text-zinc-600">{diff.tool_name}</span>
                                <span className="px-1.5 py-0.5 rounded bg-zinc-50 border-zinc-200 text-zinc-700">{OP_LABEL[diff.op]}</span>
                              </div>
                              {diff.output_changed && (
                                <div className="space-y-1">
                                  <div className="text-[10px] text-zinc-500 mb-0.5">Left output</div>
                                  <pre className="p-1 rounded border text-[10px] font-mono overflow-x-auto whitespace-pre-wrap break-words bg-zinc-900/10 border-zinc-200">{JSON.stringify(diff.left_output, null, 2)}</pre>
                                  <div className="text-[10px] text-zinc-500 mb-0.5">Right output</div>
                                  <pre className="p-1 rounded border text-[10px] font-mono overflow-x-auto whitespace-pre-wrap break-words bg-zinc-900/10 border-zinc-200">{JSON.stringify(diff.right_output, null, 2)}</pre>
                                </div>
                              )}
                              {(diff.left_error || diff.right_error) && (
                                <div className="mt-1 text-[10px] font-medium text-red-700 bg-red-50/50 p-1 rounded">Left error:{String(diff.left_error)} Right error:{String(diff.right_error)}</div>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </>
                )}
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
