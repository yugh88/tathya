"use client";
import { useState } from "react";
import { api } from "@/lib/api";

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
  const signIn = async (user: string, password: string) => {
    setBusy(user); setErr(null);
    try {
      const r = await api("/api/auth/login", { method: "POST", json: { username: user, password } });
      sessionStorage.setItem("tathya.session", JSON.stringify(r));
      window.location.href = "/";
    } catch (e: any) {
      setErr(DEMO_MODE ? `${e.message}. The demo server sleeps when idle; wait about a minute and click again.` : e.message);
    } finally { setBusy(null); }
  };
  const submit = (e: React.FormEvent) => { e.preventDefault(); signIn(u, p); };
  return (
    <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", background: "#1e2a5a", padding: 20 }}>
      <form onSubmit={submit} className="card stack" style={{ width: DEMO_MODE ? "min(560px, 100%)" : "min(420px, 100%)" }} aria-labelledby="t">
        <div>
          <div className="brand" style={{ color: "#1e2a5a" }} id="t">TATHYA</div>
          <p className="muted small">Every number has a page. Every decision has a human.</p>
        </div>
        {DEMO_MODE && (
          <>
            <div role="note" style={{ background: "#eef2fb", borderRadius: 8, padding: "10px 12px" }}>
              <strong>Demo environment: just pick a role and click.</strong>
              <p className="small" style={{ margin: "4px 0 0" }}>
                These are fictional demo accounts with a public demo password, so you share nothing personal. The data is the
                public Tonbo Imaging IPO filings plus SYNTHETIC bank limits. No real or confidential data is on this server.
              </p>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
              {DEMO.map(([id, name, role, what]) => (
                <button key={id} type="button" className={id === "asha" ? "primary" : ""} disabled={!!busy}
                  onClick={() => signIn(id, DEMO_PASSWORD)} style={{ textAlign: "left", padding: "10px 12px" }}
                  aria-label={`Sign in as ${name}, ${role} (demo account)`}>
                  <strong>{busy === id ? "Signing in…" : `${role}: ${name}`}</strong>
                  <span className="small" style={{ display: "block", opacity: 0.85 }}>{what}</span>
                </button>
              ))}
            </div>
            <p className="small muted" style={{ margin: 0 }}>Start as the Analyst. To show maker ≠ checker, sign out and approve as Meera.</p>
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
        {err && <p role="alert" style={{ color: "var(--fail)" }}>{err}</p>}
        <p className="small muted">Prototype – not an official AU Bank product. Production sign-in: AU SSO with mandatory MFA, role-based access, 15-minute idle timeout.</p>
      </form>
    </main>
  );
}
