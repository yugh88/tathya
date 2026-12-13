// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { API, session, type User } from "@/lib/api";
import type { UnitMode } from "@/lib/format";

type Health = { environment?: string; data?: string; api_version?: string };
type Ctx = {
  user: User | null; unit: UnitMode; setUnit: (u: UnitMode) => void; toast: (m: string) => void;
  health: Health;
};
const SessionCtx = createContext<Ctx>(null as unknown as Ctx);
export const useSession = () => useContext(SessionCtx);


export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [unit, setUnitState] = useState<UnitMode>("crore");
  const [msg, setMsg] = useState<string | null>(null);
  const [health, setHealth] = useState<Health>({});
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
    <SessionCtx.Provider value={{ user, unit, setUnit, toast, health }}>
      {children}
      {msg && <div className="toast" role="status" aria-live="polite">{msg}</div>}
    </SessionCtx.Provider>
  );
}
