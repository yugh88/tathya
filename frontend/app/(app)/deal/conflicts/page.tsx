"use client";
import Link from "next/link";
import { useEffect } from "react";
import { CONFLICT_TYPES } from "@/components/nav";
import { useDraft, useRun } from "@/components/RunContext";
import { ErrorState, Loading, PageHead } from "@/components/Shell";
import { api } from "@/lib/api";

export default function Conflicts() {
  const { run, loading, error, refresh, toast, user } = useRun();
  const [why, setWhy] = useDraft<Record<string, string>>("conflicts.why", {});
  useEffect(() => { // deep link #EXC-… scrolls to the item
    const id = run && window.location.hash.slice(1);
    if (id) setTimeout(() => document.getElementById(id)?.scrollIntoView({ block: "center" }), 60);
  }, [run]);
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const rank = (file: string) => run.documents.find((d: any) => d.filename === file)?.hierarchy_rank ?? "–";
  const items = run.exceptions.filter((e: any) => CONFLICT_TYPES.includes(e.type));
  const choose = async (e: any, value: string) => {
    try {
      await api(`/api/exceptions/${e.exc_id}/resolve`, { method: "POST", json: { field_id: e.subject, value, reason: why[e.exc_id] || "" } });
      toast("Resolved with rationale – recorded in audit chain"); setWhy((w) => ({ ...w, [e.exc_id]: "" })); await refresh();
    } catch (err: any) { toast(err.message); }
  };
  const canResolve = user?.role === "reviewer" || user?.role === "approver";
  return (
    <div className="stack">
      <PageHead eyebrow="Evidence" title="Conflicts & source checks" lede="Values are ranked by the source hierarchy (1 = RHP … 6 = samples). The system never picks silently: a reviewer chooses and records a rationale." />
      {items.length === 0 && <div className="card">No conflicting values across sources in this run.</div>}
      {items.map((e: any) => {
        const f = run.facts[e.subject];
        const cands = e.candidates?.length ? e.candidates : f?.source ? [{ value: f.value, file: f.source.file, page: f.source.page, extractor: f.extractor }] : [];
        return (
          <div key={e.exc_id} id={e.exc_id} className="card stack" style={{ scrollMarginTop: 200 }}>
            <div className="row wrap">{f ? <Link href={`/deal/evidence?f=${encodeURIComponent(e.subject)}`}><b>{f.field_name}</b></Link> : <b>{e.subject}</b>}<span className={`chip ${e.severity === "high" || e.severity === "critical" ? "fail" : "cond"}`}>{e.type.replace(/_/g, " ")}</span><span className="chip muted">{e.status}</span><span className="small muted right">{e.exc_id}</span></div>
            <p className="small">{e.message}</p>
            <table><thead><tr><th>Candidate value</th><th>Source</th><th className="num">Hierarchy rank</th><th>Extractor</th><th /></tr></thead>
              <tbody>{cands.map((c: any, i: number) => (
                <tr key={i}><td className="tabular"><b>{String(c.value)}</b></td><td>{c.page ? <Link href={`/deal/evidence?f=${encodeURIComponent(e.subject)}`}>{c.file} p.{c.page}</Link> : c.file}</td><td className="num">{rank(c.file)}</td><td>{c.extractor || "deterministic"}</td>
                  <td><button disabled={!canResolve || (why[e.exc_id] || "").trim().length < 5 || e.status !== "open"} onClick={() => choose(e, String(c.value))}>Choose</button></td></tr>
              ))}</tbody></table>
            {e.status === "open" && <label className="small">Rationale (required, reviewer/approver)<textarea value={why[e.exc_id] || ""} onChange={(x) => setWhy({ ...why, [e.exc_id]: x.target.value })} placeholder="e.g. Price-band ad dated 12-Oct confirms ₹665–700; Prospectus figure consistent" /></label>}
          </div>
        );
      })}
      <div className="card">
        <h2>Cross-checks against figures the issuer printed</h2>
        <table><thead><tr><th>Metric</th><th className="num">TATHYA computed</th><th className="num">Printed</th><th>Source</th><th>Result</th></tr></thead>
          <tbody>{run.cross_checks.map((c: any) => (
            <tr key={c.metric}><td>{c.metric}</td><td className="num">{c.computed}</td><td className="num">{c.certified}</td><td className="small">{c.source}</td><td><span className={`chip ${c.match ? "pass" : "fail"}`}>{c.match ? "match" : "mismatch"}</span></td></tr>
          ))}</tbody></table>
      </div>
    </div>
  );
}
