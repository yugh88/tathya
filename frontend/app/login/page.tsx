// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { OwnerMark } from "@/components/OwnerMark";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { API, api } from "@/lib/api";
import LoginWatermarks from "@/components/LoginWatermarks";

const DEMO = [["asha", "Asha", "Analyst", "Extracts and corrects values"], ["ravi", "Ravi", "Reviewer", "Reviews sections, resolves conflicts"],
  ["meera", "Meera", "Approver", "Approves the draft for IC (maker ≠ checker)"], ["audit", "Audit", "Auditor", "Read-only, sees the audit trail"]];
// Hosted prototype: fictional demo accounts with a published demo password, so judges sign in with one click and type nothing.
const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "1";
const DEMO_PASSWORD = "tathya-demo";
const POINTS = [
  ["Every number has a page", "Each value carries a verbatim quote and the page it came from in the filing."],
  ["Arithmetic in code", "Ratios and valuations are computed in Decimal by the engine, never by the model."],
  ["Every decision has a human", "Review, approval and the recommendation stay with people; maker ≠ checker."],
];

export default function Login() {
  const [u, setU] = useState("asha");
  const [p, setP] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const router = useRouter();
  // Ping the API as soon as the page opens, so a click never lands on a server that is still starting.
  const [server, setServer] = useState<"checking" | "waking" | "ready" | "down">("checking");
  const warm = useRef<Promise<void> | null>(null);
  useEffect(() => {
    router.prefetch("/");
    const slow = setTimeout(() => setServer((s) => (s === "checking" ? "waking" : s)), 1200);
    const ping = async (tries: number): Promise<void> => {
      try { const r = await fetch(API + "/api/health", { cache: "no-store" }); if (r.ok) { setServer("ready"); return; } } catch { /* starting */ }
      if (tries > 0) { await new Promise((ok) => setTimeout(ok, 3000)); return ping(tries - 1); }
      setServer("down");
    };
    warm.current = ping(30).finally(() => clearTimeout(slow));
    return () => clearTimeout(slow);
  }, [router]);
  const signIn = async (user: string, password: string) => {
    setBusy(user); setErr(null);
    try {
      await warm.current; // a click while the server starts waits for it instead of failing
      const r = await api("/api/auth/login", { method: "POST", json: { username: user, password } });
      sessionStorage.setItem("tathya.session", JSON.stringify(r));
      router.replace("/");
    } catch (e: any) {
      setErr(DEMO_MODE ? `${e.message}. Please try again in a moment.` : e.message);
    } finally { setBusy(null); }
  };
  const submit = (e: React.FormEvent) => { e.preventDefault(); signIn(u, p); };
  const status = server === "ready" ? "Demo server ready" : server === "waking" ? "Starting the demo server…"
    : server === "down" ? "The demo server is not answering. Try again in a minute." : "Connecting to the demo server…";
  return (
    <main className="login" id="main">
      <LoginWatermarks />
      <section className="login-brand" aria-labelledby="t">
        <div>
          <h1 className="login-mark" id="t">TATHYA <span lang="hi">तथ्य</span></h1>
          <p className="login-lede">IPO Note and Investment Working, drafted from the filings and checked by people.</p>
        </div>
        <ul className="login-points">
          {POINTS.map(([h, t]) => (
            <li key={h}><strong>{h}</strong><span>{t}</span></li>
          ))}
        </ul>
        <div className="login-foot small muted">
          <p>Prototype – not an official AU Bank product. Production sign-in: AU SSO with mandatory MFA, role-based access,
            15-minute idle timeout.</p>
          <p><OwnerMark /></p>
        </div>
      </section>

      <section className="login-panel">
        <div className="login-box">
          {DEMO_MODE ? (
            <>
              <div>
                <h2 className="login-title">Choose a role to sign in</h2>
                <p className="muted">One click, no password to type. These are fictional demo accounts.</p>
              </div>
              <div className="login-roles">
                {DEMO.map(([id, name, role, what]) => (
                  <button key={id} type="button" className={`login-role${id === "asha" ? " first" : ""}`} disabled={!!busy}
                    onClick={() => signIn(id, DEMO_PASSWORD)} aria-label={`Sign in as ${name}, ${role} (demo account)`}>
                    <span className="login-avatar" aria-hidden="true">{name[0]}</span>
                    <span className="login-role-text">
                      <strong>{busy === id ? "Signing in…" : role}</strong>
                      <span className="small muted">{name} · {what}</span>
                    </span>
                    <span className="login-go" aria-hidden="true">→</span>
                  </button>
                ))}
              </div>
              <p className="small muted">Start as the Analyst. To show maker ≠ checker, sign out and approve as Meera.</p>
              <p className="small row" role="status" aria-live="polite">
                <i className="dot" style={{ background: server === "ready" ? "var(--pass)" : server === "down" ? "var(--fail)" : "var(--faint)" }} aria-hidden="true" />
                {status}
              </p>
              <p className="login-note small">
                Data: the public Tonbo Imaging IPO filings plus SYNTHETIC bank limits. No real or confidential data is on this server.
              </p>
            </>
          ) : (
            <form onSubmit={submit} className="stack">
              <div>
                <h2 className="login-title">Sign in</h2>
                <p className="muted">Local environment.</p>
              </div>
              <label className="login-field"><span>User</span>
                <select value={u} onChange={(e) => setU(e.target.value)}>
                  {DEMO.map(([id, , role, what]) => <option key={id} value={id}>{id} · {role}: {what}</option>)}
                </select>
              </label>
              <label className="login-field"><span>Password</span>
                <input type="password" value={p} onChange={(e) => setP(e.target.value)} autoComplete="current-password" required />
              </label>
              <button className="btn primary login-submit" disabled={!!busy}>{busy ? "Signing in…" : "Sign in"}</button>
            </form>
          )}
          {err && <p role="alert" className="login-error small">{err}</p>}
        </div>
      </section>
    </main>
  );
}
