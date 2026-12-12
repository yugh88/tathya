"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, rq } from "@/lib/api";

type Ctx = {
  runId: string; run: any | null; error: string | null; loading: boolean; refresh: () => Promise<void>;
  /** the version on screen: null = current */
  view: number | null; setView: (v: number | null) => void;
  /** a link inside this workspace */
  href: (path: string) => string;
  /** an API path for this run at the version on screen */
  q: (path: string) => string;
};
const RunCtx = createContext<Ctx>(null as unknown as Ctx);
export const useRun = () => useContext(RunCtx);

/** One state for the whole workspace: the run keyed by its ID, at one version. Every section reads it from here,
 *  so no section can show a different run or version from the others. */
export function RunProvider({ runId, children }: { runId: string; children: React.ReactNode }) {
  const key = `tathya.view.${runId}`;
  const [run, setRun] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [view, setViewState] = useState<number | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => { // a deep link ?v=N wins; otherwise what this tab was viewing
    const fromUrl = Number(new URLSearchParams(window.location.search).get("v")) || null;
    const saved = Number(sessionStorage.getItem(key)) || null;
    setViewState(fromUrl ?? saved);
    setReady(true);
  }, [key]);
  const setView = (v: number | null) => {
    if (v) sessionStorage.setItem(key, String(v)); else sessionStorage.removeItem(key);
    setViewState(v);
  };
  const refresh = useCallback(async () => {
    try {
      const r = await api(rq("/api/run", runId, view));
      if (view && r.state.version === r.state.current_version) { sessionStorage.removeItem(key); }
      setRun(r); setError(null);
    } catch (e: any) { setError(e.message); } finally { setLoading(false); }
  }, [runId, view, key]);
  useEffect(() => { if (ready) refresh(); }, [ready, refresh]);
  const href = (path: string) => `/run/${runId}${path}`;
  const q = (path: string) => rq(path, runId, view);
  return <RunCtx.Provider value={{ runId, run, error, loading, refresh, view, setView, href, q }}>{children}</RunCtx.Provider>;
}
