// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { OwnerMark } from "@/components/OwnerMark";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { API, api } from "@/lib/api";

const DEMO = [["asha", "Asha", "Analyst", "extracts & corrects values"], ["ravi", "Ravi", "Reviewer", "reviews sections, resolves conflicts"],
  ["meera", "Meera", "Approver", "approves the draft for IC (maker ≠ checker)"], ["audit", "Audit", "Auditor", "read-only"]];
// Hosted prototype: fictional demo accounts with a published demo password, so judges never type anything personal.
const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "1";
const DEMO_PASSWORD = "tathya-demo";

export default function Login() {
  const [u, setU] = useState("asha");
  const [p, setP] = useState(DEMO_MODE ? DEMO_PASSWORD : "");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const router = useRouter();
  // Wake the API as soon as the page opens: free hosting sleeps when idle, so the wake-up overlaps with reading the page.
  const [server, setServer] = useState<"checking" | "waking" | "ready" | "down">("checking");
  const warm = useRef<Promise<void> | null>(null);
  useEffect(() => {
    router.prefetch("/");
    const slow = setTimeout(() => setServer((s) => (s === "checking" ? "waking" : s)), 1200);
    const ping = async (tries: number): Promise<void> => {
      try { const r = await fetch(API + "/api/health", { cache: "no-store" }); if (r.ok) { setServer("ready"); return; } } catch { /* asleep or starting */ }
      if (tries > 0) { await new Promise((ok) => setTimeout(ok, 3000)); return ping(tries - 1); }
      setServer("down");
    };
    warm.current = ping(30).finally(() => clearTimeout(slow));
    return () => clearTimeout(slow);
  }, [router]);
  const signIn = async (user: string, password: string) => {
    setBusy(user); setErr(null);
    try {
      await warm.current; // a click during wake-up waits for the server instead of failing
      const r = await api("/api/auth/login", { method: "POST", json: { username: user, password } });
      sessionStorage.setItem("tathya.session", JSON.stringify(r));
      router.replace("/");
    } catch (e: any) {
      setErr(DEMO_MODE ? `${e.message}. The demo server sleeps when idle; wait about a minute and click again.` : e.message);
    } finally { setBusy(null); }
  };
  const submit = (e: React.FormEvent) => { e.preventDefault(); signIn(u, p); };
  return (
    <main className="login" id="main">
      <form onSubmit={submit} className="card stack" style={{ width: DEMO_MODE ? "min(580px, 100%)" : "min(440px, 100%)", padding: 28 }} aria-labelledby="t">
        <div>
          <h1 className="wordmark" id="t" style={{ fontSize: 24 }}>TATHYA<small lang="hi">तथ्य</small></h1>
          <p className="muted" style={{ marginTop: 4 }}>Every number has a page. Every decision has a human.</p>
        </div>
        {DEMO_MODE && (
          <>
            <div role="note" style={{ background: "var(--manual-bg)", color: "var(--text)", borderRadius: 14, padding: "12px 14px" }}>
              <strong>Demo environment: just pick a role and click.</strong>
              <p className="small" style={{ margin: "4px 0 0" }}>
                These are fictional demo accounts with a public demo password, so you share nothing personal. The data is the
                public Tonbo Imaging IPO filings plus SYNTHETIC bank limits. No real or confidential data is on this server.
              </p>
            </div>
            <div className="grid g2" style={{ gap: 10 }}>
              {DEMO.map(([id, name, role, what]) => (
                <button key={id} type="button" className={id === "asha" ? "primary" : ""} disabled={!!busy}
                  onClick={() => signIn(id, DEMO_PASSWORD)} style={{ textAlign: "left", padding: "12px 14px", display: "block", fontWeight: 500 }}
                  aria-label={`Sign in as ${name}, ${role} (demo account)`}>
                  <strong>{busy === id ? "Signing in…" : `${role}: ${name}`}</strong>
                  <span className="small" style={{ display: "block", opacity: 0.85 }}>{what}</span>
                </button>
              ))}
            </div>
            <p className="small muted" style={{ margin: 0 }}>Start as the Analyst. To show maker ≠ checker, sign out and approve as Meera.</p>
            <p className="small" role="status" aria-live="polite" style={{ margin: 0, display: "flex", alignItems: "center", gap: 8 }}>
              <i className={`dot ${server === "ready" ? "pass" : server === "down" ? "fail" : ""}`} aria-hidden="true" />
              {server === "ready" ? "Demo server ready." : server === "waking" ? "Waking the demo server (free hosting sleeps when idle; up to a minute)…"
                : server === "down" ? "The demo server is not answering. Try again in a minute." : "Connecting to the demo server…"}
            </p>
          </>
        )}
        {!DEMO_MODE && (
          <>
            <label>User<br />
              <select value={u} onChange={(e) => setU(e.target.value)} style={{ width: "100%" }}>
                {DEMO.map(([id, , role, what]) => <option key={id} value={id}>{id} — {role}: {what}</option>)}
              </select>
            </label>
            <label>Password<br /><input type="password" value={p} onChange={(e) => setP(e.target.value)} style={{ width: "100%" }} autoComplete="current-password" required /></label>
            <button className="primary" disabled={!!busy}>{busy ? "Signing in…" : "Sign in"}</button>
          </>
        )}
        {err && <p role="alert" className="chip fail" style={{ whiteSpace: "normal", borderRadius: 12, padding: "8px 12px" }}>{err}</p>}
        <p className="small muted">Prototype – not an official AU Bank product. Production sign-in: AU SSO with mandatory MFA, role-based access, 15-minute idle timeout.</p>
        <p className="small muted"><OwnerMark /></p>
      </form>
    </main>
  );
}
