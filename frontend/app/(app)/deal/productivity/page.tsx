"use client";
import { useEffect, useState } from "react";
import { ErrorState, Loading, PageHead } from "@/components/Shell";
import { api } from "@/lib/api";

export default function Productivity() {
  const [ev, setEv] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api("/api/metrics/eval").then(setEv).catch((e) => setErr(e.message)); }, []);
  if (err) return <ErrorState msg={err} />;
  if (!ev?.productivity) return <Loading />;
  const p = ev.productivity, t = ev.timing;
  const manual = p.baseline_manual_hours_ASSUMPTION, tathya = p.machine_hours_measured + p.reviewer_hours_ASSUMPTION;
  return (
    <div className="stack">
      <PageHead eyebrow="Govern" title="Productivity" lede="Machine time is measured on this run. Manual baseline and reviewer hours are labelled assumptions until a DCM time study replaces them." />
      <div className="grid g3">
        <div className="card stat tile"><span className="muted small">Time-to-first-draft reduction</span><b>{Math.round(p.reduction * 100)}%</b><span className="small">target ≥60%</span></div>
        <div className="card stat tile"><span className="muted small">Machine time (measured)</span><b>{(p.machine_hours_measured * 3600).toFixed(1)} s</b><span className="small">{t.rhp_pages}-page RHP parse {t.rhp_cold_parse_seconds}s + pipeline {t.pipeline_warm_seconds}s</span></div>
        <div className="card stat tile"><span className="muted small">Analyst hours freed / IPO</span><b>{(manual - p.reviewer_hours_ASSUMPTION).toFixed(1)} h</b><span className="small">assumption – validate with DCM</span></div>
      </div>
      <div className="card stack">
        <h2>First draft: manual vs TATHYA</h2>
        {[["Manual (assumed)", manual, "var(--text-4)"], ["TATHYA: compute + review", tathya, "var(--brand)"]].map(([l, h, c]) => (
          <div key={l as string}><div className="row small"><span>{l}</span><span className="right tabular">{(h as number).toFixed(2)} h</span></div>
            <div className="bar" style={{ height: 14 }}><i style={{ width: `${((h as number) / manual) * 100}%`, background: c as string }} /></div></div>
        ))}
        <table><thead><tr><th>Manual step (baseline assumption)</th><th className="num">Hours</th></tr></thead><tbody>
          {Object.entries(p.baseline_breakdown).map(([k, v]: any) => <tr key={k}><td>{k}</td><td className="num">{v}</td></tr>)}
        </tbody></table>
        <p className="small muted">Machine time is measured on this run. Baseline and reviewer hours are labelled assumptions to be replaced by a DCM time study in the PoC.</p>
      </div>
    </div>
  );
}
