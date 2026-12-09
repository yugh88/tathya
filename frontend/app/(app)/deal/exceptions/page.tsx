"use client";
import Link from "next/link";
import { useEffect } from "react";
import { excTarget } from "@/components/nav";
import { useDraft, useRun } from "@/components/RunContext";
import { ErrorState, Loading, PageHead } from "@/components/Shell";
import { api } from "@/lib/api";
import { STATUS_TONE } from "@/lib/format";

export default function Exceptions() {
  const { run, loading, error, toast } = useRun();
  const [type, setType] = useDraft("exceptions.type", "all");
  const [sev, setSev] = useDraft("exceptions.sev", "all");
  const [note, setNote] = useDraft<Record<string, string>>("exceptions.note", {});
  useEffect(() => {
    const id = run && window.location.hash.slice(1);
    if (id) setTimeout(() => document.getElementById(id)?.scrollIntoView({ block: "center" }), 60);
  }, [run]);
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const types = Array.from(new Set(run.exceptions.map((e: any) => e.type))) as string[];
  const rows = run.exceptions.filter((e: any) => (type === "all" || e.type === type) && (sev === "all" || e.severity === sev));
  const comment = async (e: any) => {
    try { await api("/api/comments", { method: "POST", json: { subject: e.exc_id, text: note[e.exc_id] || "" } }); toast("Comment added to audit trail"); setNote({ ...note, [e.exc_id]: "" }); }
    catch (x: any) { toast(x.message); }
  };
  const target = (e: any) => excTarget(e, run);
  return (
    <div className="stack">
      <PageHead eyebrow="Evidence" title="Exceptions" lede="Everything the system would not decide on its own. Each one links to the exact field, calculation or check that resolves it." />
      <div className="row wrap">
        <select value={type} onChange={(e) => setType(e.target.value)} aria-label="Type"><option value="all">All types</option>{types.map((t) => <option key={t} value={t}>{t.replace(/_/g, " ")}</option>)}</select>
        <select value={sev} onChange={(e) => setSev(e.target.value)} aria-label="Severity"><option value="all">All severities</option>{["critical", "high", "medium", "low"].map((s) => <option key={s}>{s}</option>)}</select>
        <span className="muted small">{rows.length} of {run.exceptions.length}</span>
      </div>
      <div className="card flush">
        <table><thead><tr><th>ID</th><th>Type</th><th>Severity</th><th>Subject</th><th>Message</th><th>Status</th><th>Action</th></tr></thead>
          <tbody>{rows.map((e: any) => (
            <tr key={e.exc_id} id={e.exc_id} style={{ scrollMarginTop: 200 }}><td className="small tabular">{e.exc_id}</td><td>{e.type.replace(/_/g, " ")}</td><td><span className={`chip ${STATUS_TONE[e.severity]}`}>{e.severity}</span></td>
              <td className="small"><Link href={target(e)}>{e.subject}</Link></td><td className="small" style={{ maxWidth: 520, minWidth: 240 }}>{e.message}</td><td><span className={`chip ${STATUS_TONE[e.status]}`}>{e.status}</span></td>
              <td className="small" style={{ minWidth: 210 }}><Link href={target(e)}>Resolve →</Link>
                <div className="row" style={{ marginTop: 6 }}><input className="grow" value={note[e.exc_id] || ""} onChange={(x) => setNote({ ...note, [e.exc_id]: x.target.value })} placeholder="Comment" aria-label={`Comment on ${e.exc_id}`} /><button onClick={() => comment(e)} disabled={!(note[e.exc_id] || "").trim()}>Add</button></div></td></tr>
          ))}</tbody></table>
      </div>
    </div>
  );
}
