"use client";
import { useEffect, useState } from "react";
import { useDraft } from "@/components/RunContext";
import { ErrorState, Loading, PageHead } from "@/components/Shell";
import { api, blobUrl } from "@/lib/api";

export default function Audit() {
  const [a, setA] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [q, setQ] = useDraft("audit.q", "");
  const [onlyReview, setOnlyReview] = useDraft("audit.onlyReview", true);
  useEffect(() => { api("/api/audit?limit=2000").then(setA).catch((e) => setErr(e.message)); }, []);
  if (err) return <ErrorState msg={err} />;
  if (!a) return <Loading />;
  const items = a.items.filter((e: any) => (!onlyReview || !e.actor.startsWith("system:")) && (!q || JSON.stringify(e).toLowerCase().includes(q.toLowerCase())));
  const exportCsv = async () => { const u = await blobUrl("/api/audit/export.csv"); const l = document.createElement("a"); l.href = u; l.download = "audit_trail.csv"; l.click(); };
  return (
    <div className="stack">
      <PageHead eyebrow="Govern" title="Versions & audit">
        <span className={`chip ${a.intact ? "pass" : "fail"}`} title={a.message}>{a.intact ? "✓ Hash chain verified" : `Chain broken at #${a.broken_at}`}</span>
        <span className="small muted tabular">{a.events} events · head {a.head.slice(0, 12)}…</span>
        <button className="right" onClick={exportCsv}>Export CSV</button>
      </PageHead>
      <div className="row wrap">
        <input placeholder="Filter (field, user, action)…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter events" />
        <label className="small"><input type="checkbox" checked={onlyReview} onChange={(e) => setOnlyReview(e.target.checked)} /> reviewer actions only</label>
      </div>
      <div className="card timeline">
        {items.length === 0 && <p className="muted">No events match. Reviewer actions appear here with before/after values, reason and version.</p>}
        {items.slice(0, 400).map((e: any) => (
          <div key={e.seq} className="ev-item">
            <div className="row wrap small"><b>#{e.seq}</b><span>{new Date(e.timestamp).toLocaleString("en-IN")}</span><span className="chip">{e.actor}</span><b>{e.action}</b><span className="muted">{e.subject}</span>{e.version > 1 && <span className="chip ai">v{e.version}</span>}</div>
            {(e.before !== null || e.after !== null) && (
              <div className="small tabular" style={{ overflowWrap: "anywhere" }}>
                {e.before !== null && <span style={{ color: "var(--fail)", textDecoration: "line-through" }}>{JSON.stringify(e.before)}</span>}
                {e.before !== null && e.after !== null && " → "}
                {e.after !== null && <span style={{ color: "var(--pass)" }}>{JSON.stringify(e.after)}</span>}
              </div>
            )}
            {e.reason && <div className="small muted">{e.reason}</div>}
            <div className="small muted" style={{ fontFamily: "var(--mono)", overflowWrap: "anywhere" }}>hash {e.hash.slice(0, 16)}… ← prev {e.prev_hash.slice(0, 16)}…</div>
          </div>
        ))}
      </div>
    </div>
  );
}
