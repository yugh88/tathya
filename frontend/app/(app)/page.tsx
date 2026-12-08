"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ErrorState, Loading } from "@/components/Shell";
import { api } from "@/lib/api";

function since(iso: string) {
  const h = (Date.now() - new Date(iso).getTime()) / 3.6e6;
  return h < 1 ? `${Math.round(h * 60)} min` : h < 48 ? `${h.toFixed(1)} h` : `${Math.round(h / 24)} d`;
}

export default function Inbox() {
  const [deals, setDeals] = useState<any[] | null>(null);
  const [ev, setEv] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    api("/api/deals").then(setDeals).catch((e) => setErr(e.message));
    api("/api/metrics/eval").then(setEv).catch(() => {});
  }, []);
  if (err) return <ErrorState msg={err} />;
  if (!deals) return <Loading />;
  const tone = (s: string) => (s.startsWith("Approved") ? "pass" : s === "Blocked" ? "fail" : s === "Needs review" ? "cond" : "ai");
  return (
    <div className="stack">
      <div className="row"><h1>Deal inbox</h1><span className="muted">IPO appraisals in progress</span></div>
      <div className="card" style={{ padding: 0 }}>
        <table>
          <thead><tr><th>Issuer</th><th>Board</th><th>Status</th><th>Policy</th><th className="num">Facts</th><th className="num">Open exceptions</th><th>Confidence</th><th>SLA (since run)</th><th /></tr></thead>
          <tbody>
            {deals.map((d) => (
              <tr key={d.id}>
                <td><b>{d.issuer}</b><div className="small muted">{d.id} · as-of {d.as_of} {d.synthetic_limits && <span className="badge-syn">SYNTHETIC</span>}</div></td>
                <td>{d.board}</td>
                <td><span className={`chip ${tone(d.status)}`}>{d.status}</span></td>
                <td><span className={`chip ${d.conclusion === "BLOCKED" ? "fail" : "manual"}`}>{d.conclusion}</span><div className="small muted">{d.policy_version}</div></td>
                <td className="num">{d.facts}</td>
                <td className="num">{d.open_exceptions} / {d.exceptions}</td>
                <td><div className="ring" style={{ ["--p" as any]: Math.round(d.avg_confidence * 100) }} aria-label={`average confidence ${Math.round(d.avg_confidence * 100)}%`}><span>{Math.round(d.avg_confidence * 100)}%</span></div></td>
                <td className="tabular">{since(d.started_at)}<div className="small muted">target: same business day</div></td>
                <td><Link href="/deal/evidence"><button className="primary">Open</button></Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {ev?.extraction && (
        <div className="grid g4">
          <div className="card stat"><span className="muted small">Extraction accuracy (gold set)</span><b>{(ev.extraction.accuracy * 100).toFixed(1)}%</b><span className="small">{ev.extraction.correct}/{ev.extraction.n} fields · target ≥95%</span></div>
          <div className="card stat"><span className="muted small">Numeric accuracy</span><b>{ev.numeric.correct}/{ev.numeric.n}</b><span className="small">oracle · {ev.numeric.certified_match}/{ev.numeric.certified_n} issuer-printed</span></div>
          <div className="card stat"><span className="muted small">Material facts cited</span><b>{(ev.traceability.coverage * 100).toFixed(0)}%</b><span className="small">{ev.traceability.material_cited}/{ev.traceability.material} with page + quote</span></div>
          <div className="card stat"><span className="muted small">Pipeline run (warm)</span><b>{ev.timing?.pipeline_warm_seconds}s</b><span className="small">{ev.timing?.rhp_pages}-page RHP cold parse {ev.timing?.rhp_cold_parse_seconds}s</span></div>
        </div>
      )}
      <p className="small muted">Gold set is team-labelled, not the organiser answer key. Policy is a placeholder until the extract is received; limits are SYNTHETIC.</p>
    </div>
  );
}
