"use client";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { API, session, type User } from "@/lib/api";
import type { UnitMode } from "@/lib/format";

type Health = { environment?: string; data?: string; api_version?: string };
type Ctx = {
  user: User | null; unit: UnitMode; setUnit: (u: UnitMode) => void; toast: (m: string) => void;
  drafts: React.MutableRefObject<Map<string, unknown>>; health: Health;
};
const SessionCtx = createContext<Ctx>(null as unknown as Ctx);
export const useSession = () => useContext(SessionCtx);

/** useState that survives switching sections: unsaved form input lives in the app shell, not in the page. */
export function useDraft<T>(key: string, init: T): [T, (v: T | ((p: T) => T)) => void] {
  const { drafts } = useSession();
  const [v, setV] = useState<T>(() => (drafts.current.has(key) ? (drafts.current.get(key) as T) : init));
  const set = useCallback((n: T | ((p: T) => T)) => setV((prev) => {
    const next = typeof n === "function" ? (n as (p: T) => T)(prev) : n;
    drafts.current.set(key, next);
    return next;
  }), [key, drafts]);
  return [v, set];
}

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [unit, setUnitState] = useState<UnitMode>("crore");
  const [msg, setMsg] = useState<string | null>(null);
  const [health, setHealth] = useState<Health>({});
  const drafts = useRef(new Map<string, unknown>());
  useEffect(() => {
    const s = session();
    if (!s) { window.location.href = "/login"; return; }
    setUser(s);
    setUnitState((localStorage.getItem("tathya.unit") as UnitMode) || "crore");
    fetch(API + "/api/health").then((r) => r.json()).then(setHealth).catch(() => setHealth({}));
  }, []);
  const setUnit = (u: UnitMode) => { localStorage.setItem("tathya.unit", u); setUnitState(u); };
  const toast = useCallback((m: string) => { setMsg(m); setTimeout(() => setMsg(null), 4000); }, []);
  if (!user) return null;
  return (
    <SessionCtx.Provider value={{ user, unit, setUnit, toast, drafts, health }}>
      {children}
      {msg && <div className="toast" role="status" aria-live="polite">{msg}</div>}
    </SessionCtx.Provider>
  );
}
