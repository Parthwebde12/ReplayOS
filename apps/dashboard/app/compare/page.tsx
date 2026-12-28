"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  compareTraces,
  listTraces,
  type CompareResponse,
  type TraceItem,
} from "@/lib/api";

const TOKEN_STORAGE_KEY = "replayos_token";

export default function ComparePage() {
  const [token, setToken] = useState("");
  const [traces, setTraces] = useState<TraceItem[]>([]);
  const [leftId, setLeftId] = useState("");
  const [rightId, setRightId] = useState("");
  const [result, setResult] = useState<CompareResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const loadList = useCallback(async (authToken: string) => {
    if (!authToken) return;
    try {
      const items = await listTraces(authToken);
      setTraces(items);
      if (items.length >= 1) setLeftId(items[0].trace_id);
      if (items.length >= 2) setRightId(items[1].trace_id);
      else if (items.length === 1) setRightId(items[0].trace_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load traces.");
    }
  }, []);

  useEffect(() => {
    const saved = window.sessionStorage.getItem(TOKEN_STORAGE_KEY) ?? "";
    if (saved) {
      setToken(saved);
      void loadList(saved);
    }
  }, [loadList]);

  const handleSwap = () => {
    setLeftId(rightId);
    setRightId(leftId);
    setResult(null);
    setCopied(false);
  };

  const handleCopyJson = async () => {
    if (!result) return;
    try {
      await navigator.clipboard.writeText(JSON.stringify(result, null, 2));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setError("Failed to copy comparison JSON to clipboard.");
    }
  };

  const handleCompare = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!leftId || !rightId || !token) return;
    setLoading(true);
    setError(null);
    try {
      setResult(await compareTraces(leftId, rightId, token));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comparison failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto px-4 py-5 space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-zinc-200">
        <div className="flex items-center gap-3">
          <h1 className="text-base font-semibold text-zinc-900">ReplayOS</h1>
          <span className="text-xs px-2 py-0.5 rounded border border-zinc-200 text-zinc-600 font-mono">
            127.0.0.1:8742
          </span>
          <nav className="flex items-center gap-1 text-xs ml-1" aria-label="Primary">
            <Link href="/" className="px-2.5 py-1 rounded text-zinc-600 hover:text-zinc-900">
              Traces
            </Link>
            <Link
              href="/compare"
              className="px-2.5 py-1 rounded bg-zinc-100 font-medium text-zinc-900"
            >
              Compare
            </Link>
          </nav>
        </div>
      </header>

      {error && (
        <div className="p-3 rounded border border-red-300 bg-red-50 text-xs text-red-700">
          {error}
        </div>
      )}

      {!token ? (
        <div className="p-6 rounded border border-zinc-200 bg-zinc-50 text-sm text-zinc-600">
          Connect your collector token on the{" "}
          <Link href="/" className="text-blue-600 hover:underline">
            Traces
          </Link>{" "}
          tab first.
        </div>
      ) : (
        <>
          <form
            onSubmit={handleCompare}
            className="p-4 rounded-md border border-zinc-200 bg-white flex flex-wrap items-end gap-3"
          >
            <div className="flex-1 min-w-44 space-y-1">
              <label htmlFor="left-trace" className="block text-xs font-medium text-zinc-700">
                Left trace
              </label>
              <select
                id="left-trace"
                value={leftId}
                onChange={(e) => setLeftId(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs rounded border border-zinc-300 bg-white"
              >
                {traces.map((t) => (
                  <option key={t.trace_id} value={t.trace_id}>
                    {t.name ? `${t.name} (${t.trace_id})` : t.trace_id}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex-1 min-w-44 space-y-1">
              <label htmlFor="right-trace" className="block text-xs font-medium text-zinc-700">
                Right trace
              </label>
              <select
                id="right-trace"
                value={rightId}
                onChange={(e) => setRightId(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs rounded border border-zinc-300 bg-white"
              >
                {traces.map((t) => (
                  <option key={t.trace_id} value={t.trace_id}>
                    {t.name ? `${t.name} (${t.trace_id})` : t.trace_id}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              onClick={handleSwap}
              disabled={traces.length < 2}
              className="px-3 py-1.5 text-xs font-medium rounded border border-zinc-300 bg-white text-zinc-700 hover:bg-zinc-50 disabled:opacity-50"
            >
              Swap
            </button>
            <button
              type="submit"
              disabled={loading || traces.length === 0}
              className="px-3 py-1.5 text-xs font-medium rounded bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {loading ? "Comparing..." : "Compare"}
            </button>
          </form>

          {result && (
            <div className="border border-zinc-200 rounded-md bg-white p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-medium">
                  {result.left_trace_id} vs {result.right_trace_id}
                </span>
                <div className="flex items-center gap-2">
                  <span className={result.has_differences ? "text-red-600" : "text-emerald-700"}>
                    {result.has_differences ? "Differences found" : "Identical tool calls"}
                  </span>
                  <button
                    type="button"
                    onClick={() => void handleCopyJson()}
                    className="px-2 py-1 rounded border border-zinc-300 bg-white text-zinc-700 hover:bg-zinc-50"
                  >
                    {copied ? "Copied" : "Copy JSON"}
                  </button>
                </div>
              </div>

              <div className="space-y-2">
                {result.blocks.map((block, idx) => (
                  <div key={idx} className="p-3 rounded border border-zinc-200 bg-zinc-50 space-y-2">
                    <div className="text-xs font-mono font-medium uppercase text-zinc-600">
                      {block.op}
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs font-mono">
                      <div className="space-y-1">
                        <div className="text-zinc-500">Left</div>
                        {block.left.length === 0 ? (
                          <div className="text-zinc-400">—</div>
                        ) : (
                          block.left.map((c) => (
                            <div key={c.sequence} className="p-2 rounded border border-zinc-200 bg-white">
                              <div>
                                #{c.sequence} {c.tool_name}({c.normalized_args})
                              </div>
                              <div className="text-zinc-600 mt-1 break-all">
                                out: {JSON.stringify(c.output)}
                              </div>
                            </div>
                          ))
                        )}
                      </div>
                      <div className="space-y-1">
                        <div className="text-zinc-500">Right</div>
                        {block.right.length === 0 ? (
                          <div className="text-zinc-400">—</div>
                        ) : (
                          block.right.map((c) => (
                            <div key={c.sequence} className="p-2 rounded border border-zinc-200 bg-white">
                              <div>
                                #{c.sequence} {c.tool_name}({c.normalized_args})
                              </div>
                              <div className="text-zinc-600 mt-1 break-all">
                                out: {JSON.stringify(c.output)}
                              </div>
                            </div>
                          ))
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
