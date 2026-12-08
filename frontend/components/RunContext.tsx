"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, session, type User } from "@/lib/api";
import type { UnitMode } from "@/lib/format";

type Ctx = {
  run: any | null; error: string | null; loading: boolean; refresh: () => Promise<void>;
  user: User | null; unit: UnitMode; setUnit: (u: UnitMode) => void; toast: (m: string) => void;
};
const RunCtx = createContext<Ctx>(null as unknown as Ctx);
export const useRun = () => useContext(RunCtx);

export function RunProvider({ children }: { children: React.ReactNode }) {
  const [run, setRun] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [unit, setUnitState] = useState<UnitMode>("crore");
  const [msg, setMsg] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try { setRun(await api("/api/run")); setError(null); } catch (e: any) { setError(e.message); } finally { setLoading(false); }
  }, []);
  useEffect(() => {
    const s = session();
    if (!s) { window.location.href = "/login"; return; }
    setUser(s);
    setUnitState((localStorage.getItem("tathya.unit") as UnitMode) || "crore");
    refresh();
  }, [refresh]);
  const setUnit = (u: UnitMode) => { localStorage.setItem("tathya.unit", u); setUnitState(u); };
  const toast = (m: string) => { setMsg(m); setTimeout(() => setMsg(null), 3500); };
  return (
    <RunCtx.Provider value={{ run, error, loading, refresh, user, unit, setUnit, toast }}>
      {children}
      {msg && <div className="toast" role="status" aria-live="polite">{msg}</div>}
    </RunCtx.Provider>
  );
}
