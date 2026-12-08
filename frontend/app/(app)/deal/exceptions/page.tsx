"use client";
import Link from "next/link";
import { useState } from "react";
import { useRun } from "@/components/RunContext";
import { ErrorState, Loading } from "@/components/Shell";
import { api } from "@/lib/api";
import { STATUS_TONE } from "@/lib/format";

export default function Exceptions() {
  const { run, loading, error, toast } = useRun();
  const [type, setType] = useState("all");
  const [sev, setSev] = useState("all");
  const [note, setNote] = useState<Record<string, string>>({});
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const types = Array.from(new Set(run.exceptions.map((e: any) => e.type))) as string[];
  const rows = run.exceptions.filter((e: any) => (type === "all" || e.type === type) && (sev === "all" || e.severity === sev));
  const comment = async (e: any) => {
    try { await api("/api/comments", { method: "POST", json: { subject: e.exc_id, text: note[e.exc_id] || "" } }); toast("Comment added to audit trail"); setNote({ ...note, [e.exc_id]: "" }); }
    catch (x: any) { toast(x.message); }
  };
  const target = (e: any) => (["conflicting_values", "stale_market_data", "low_confidence"].includes(e.type) ? "/deal/conflicts" : e.type.startsWith("policy") ? "/deal/policy" : e.type === "unsupported_calculation" ? "/deal/calculations" : `/deal/evidence?f=${encodeURIComponent(e.subject)}`);
  return (
    <div className="stack">
      <h1>Exceptions</h1>
      <div className="row wrap">
        <select value={type} onChange={(e) => setType(e.target.value)} aria-label="Type"><option value="all">All types</option>{types.map((t) => <option key={t} value={t}>{t.replace(/_/g, " ")}</option>)}</select>
        <select value={sev} onChange={(e) => setSev(e.target.value)} aria-label="Severity"><option value="all">All severities</option>{["critical", "high", "medium", "low"].map((s) => <option key={s}>{s}</option>)}</select>
        <span className="muted small">{rows.length} of {run.exceptions.length}</span>
      </div>
      <div className="card" style={{ padding: 0 }}>
        <table><thead><tr><th>ID</th><th>Type</th><th>Severity</th><th>Subject</th><th>Message</th><th>Status</th><th>Action</th></tr></thead>
          <tbody>{rows.map((e: any) => (
            <tr key={e.exc_id}><td className="small">{e.exc_id}</td><td>{e.type.replace(/_/g, " ")}</td><td><span className={`chip ${STATUS_TONE[e.severity]}`}>{e.severity}</span></td>
              <td className="small">{e.subject}</td><td className="small" style={{ maxWidth: 520 }}>{e.message}</td><td><span className={`chip ${STATUS_TONE[e.status]}`}>{e.status}</span></td>
              <td className="small" style={{ minWidth: 210 }}><Link href={target(e)}>Resolve →</Link>
                <div className="row" style={{ marginTop: 6 }}><input value={note[e.exc_id] || ""} onChange={(x) => setNote({ ...note, [e.exc_id]: x.target.value })} placeholder="Comment" aria-label={`Comment on ${e.exc_id}`} /><button onClick={() => comment(e)} disabled={!(note[e.exc_id] || "").trim()}>Add</button></div></td></tr>
          ))}</tbody></table>
      </div>
    </div>
  );
}
