"use client";
import { useState } from "react";
import { api } from "@/lib/api";

const DEMO = [["asha", "Analyst – extracts & corrects"], ["ravi", "Reviewer – reviews sections, resolves conflicts"],
  ["meera", "Approver – approves draft for IC (maker ≠ checker)"], ["audit", "Auditor – read-only"]];

export default function Login() {
  const [u, setU] = useState("asha");
  const [p, setP] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(null);
    try {
      const r = await api("/api/auth/login", { method: "POST", json: { username: u, password: p } });
      sessionStorage.setItem("tathya.session", JSON.stringify(r));
      window.location.href = "/";
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", background: "#1e2a5a", padding: 20 }}>
      <form onSubmit={submit} className="card stack" style={{ width: "min(420px, 100%)" }} aria-labelledby="t">
        <div>
          <div className="brand" style={{ color: "#1e2a5a" }} id="t">TATHYA</div>
          <p className="muted small">Every number has a page. Every decision has a human.</p>
        </div>
        <label>User<br />
          <select value={u} onChange={(e) => setU(e.target.value)} style={{ width: "100%" }}>
            {DEMO.map(([id, d]) => <option key={id} value={id}>{id} — {d}</option>)}
          </select>
        </label>
        <label>Password<br /><input type="password" value={p} onChange={(e) => setP(e.target.value)} style={{ width: "100%" }} autoComplete="current-password" required /></label>
        {err && <p role="alert" style={{ color: "var(--fail)" }}>{err}</p>}
        <button className="primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        <p className="small muted">Prototype – not an official AU Bank product. Demo roles only; production uses AU SSO with MFA.</p>
      </form>
    </main>
  );
}
