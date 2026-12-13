// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { rq } from "@/lib/api";
import { invalidateRun, useRunQuery, useSummary } from "@/lib/store";

type Ctx = {
  runId: string; run: any | null; summary: any | null; error: string | null; loading: boolean; refresh: () => Promise<void>;
  /** the version on screen: null = current */
  view: number | null; setView: (v: number | null) => void;
  /** a link inside this workspace */
  href: (path: string) => string;
  /** an API path for this run at the version on screen */
  q: (path: string) => string;
};
const RunCtx = createContext<Ctx>(null as unknown as Ctx);
export const useRun = () => useContext(RunCtx);

/** One state for the whole workspace: the run keyed by its ID, at one version, read from the shared query cache. */
export function RunProvider({ runId, children }: { runId: string; children: React.ReactNode }) {
  const key = `tathya.view.${runId}`;
  const qc = useQueryClient();
  const [view, setViewState] = useState<number | null>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => { // a deep link ?v=N wins; otherwise what this tab was viewing
    const fromUrl = Number(new URLSearchParams(window.location.search).get("v")) || null;
    setViewState(fromUrl ?? (Number(sessionStorage.getItem(key)) || null));
    setReady(true);
  }, [key]);
  const setView = (v: number | null) => {
    if (v) sessionStorage.setItem(key, String(v)); else sessionStorage.removeItem(key);
    setViewState(v);
  };
  const runQ = useRunQuery(runId, ready ? view : null);
  const sumQ = useSummary(runId, ready ? view : null);
  const run = runQ.data ?? null;
  useEffect(() => { // viewing "old" a version that is the current one: drop the pin
    if (view && run?.state && run.state.version === run.state.current_version) { sessionStorage.removeItem(key); setViewState(null); }
  }, [view, run, key]);
  const refresh = useCallback(async () => { invalidateRun(qc, runId); }, [qc, runId]);
  const href = (path: string) => `/run/${runId}${path}`;
  const q = (path: string) => rq(path, runId, view);
  return (
    <RunCtx.Provider value={{ runId, run, summary: sumQ.data ?? null, error: runQ.error ? (runQ.error as Error).message : null,
                              loading: runQ.isPending, refresh, view, setView, href, q }}>
      {children}
    </RunCtx.Provider>
  );
}
