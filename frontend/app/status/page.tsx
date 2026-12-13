// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { OwnerMark } from "@/components/OwnerMark";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

type Health = { ok: boolean; web: { ok: boolean }; checked_at: string;
  api: { ok?: boolean; latency_ms?: number; error?: string; environment?: string; data?: string; api_version?: string; commit?: string | null;
    started_at?: string; uptime_s?: number; checks?: Record<string, boolean> } };
const LABEL: Record<string, string> = { reference_run: "Reference run loaded", audit_chain: "Audit hash chain intact", storage_writable: "Storage writable" };

function uptime(s?: number) {
  if (s === undefined) return "–";
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return d ? `${d} d ${h} h` : h ? `${h} h ${m} min` : `${m} min`;
}

/** Public status page: polls /health every 30 s. No sign-in, no run data. */
export default function Status() {
  const [h, setH] = useState<Health | null>(null);
  const [err, setErr] = useState(false);
  const load = useCallback(() => fetch("/health", { cache: "no-store" }).then((r) => r.json()).then((x) => { setH(x); setErr(false); }).catch(() => setErr(true)), []);
  useEffect(() => { load(); const t = setInterval(load, 30_000); return () => clearInterval(t); }, [load]);
  const rows: [string, boolean | undefined][] = h ? [["Web app", h.web.ok], ["API", h.api.ok], ...Object.entries(h.api.checks || {}).map(([k, v]) => [LABEL[k] || k, v] as [string, boolean])] : [];
  return (
    <main className="plain" id="main">
      <div className="stack" style={{ maxWidth: 760, margin: "0 auto" }}>
        <header className="row"><span className="wordmark">TATHYA<small lang="hi">तथ्य</small></span><span className="right small"><Link href="/login">Sign in</Link></span></header>
        <div className="page-head"><div><h1>Status</h1><p className="lede-1">Checked every 30 seconds from this page. Prototype: public filings and SYNTHETIC limits only.</p></div></div>
        <section className="card sc" aria-labelledby="overall">
          <header className="sc-head"><div className="sc-title"><h2 id="overall">{err ? "Status unavailable" : !h ? "Checking…" : h.ok ? "All systems operational" : "Degraded"}</h2>
            <p className="sc-purpose">{h ? `Last checked ${new Date(h.checked_at).toLocaleString("en-IN")} · API answered in ${h.api.latency_ms} ms` : "…"}</p></div>
            {h && <span className={`chip st ${h.ok ? "pass" : "fail"}`} data-testid="overall">{h.ok ? "PASS" : "FAIL"}</span>}</header>
          <div className="sc-body">
            <table>
              <tbody>{rows.map(([n, ok]) => (
                <tr key={n}><td>{n}</td><td className="num"><span className={`chip st mini ${ok ? "pass" : "fail"}`}>{ok ? "PASS" : "FAIL"}</span></td></tr>
              ))}</tbody>
            </table>
            {h && <dl className="grid g3 small">
              <div><dt className="muted">Environment</dt><dd>{h.api.environment || "–"}</dd></div>
              <div><dt className="muted">API version</dt><dd>{h.api.api_version || "–"}{h.api.commit ? ` · ${h.api.commit}` : ""}</dd></div>
              <div><dt className="muted">API up for</dt><dd>{uptime(h.api.uptime_s)}</dd></div>
            </dl>}
            <p className="small muted">Machine-readable: <a href="/health">/health</a></p>
            <p className="small muted"><OwnerMark /></p>
          </div>
        </section>
      </div>
    </main>
  );
}
