"use client";
import { useState } from "react";
import { useDraft, useRun } from "@/components/RunContext";
import { ErrorState, Loading, PageHead } from "@/components/Shell";
import { api } from "@/lib/api";

export default function Ingest() {
  const { run, loading, error, refresh, toast, user } = useRun();
  const [file, setFile] = useDraft<File | null>("ingest.file", null);
  const [owner, setOwner] = useDraft("ingest.owner", "DCM");
  const [conf, setConf] = useDraft("ingest.conf", "Confidential");
  const [ver, setVer] = useDraft("ingest.ver", "");
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState(false);
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const can = user?.role === "analyst" || user?.role === "reviewer";
  const upload = async () => {
    if (!file) return;
    setBusy(true);
    const fd = new FormData(); fd.append("file", file); fd.append("owner", owner); fd.append("confidentiality", conf); fd.append("version_date", ver);
    try { const r = await api("/api/ingest", { method: "POST", body: fd }); toast(`Quarantine passed · sha256 ${r.sha256.slice(0, 12)}…`); setFile(null); }
    catch (e: any) { toast(e.message); } finally { setBusy(false); }
  };
  const rerun = async () => {
    setBusy(true);
    try { const r = await api("/api/runs", { method: "POST" }); toast(`Run ${r.run_id}: ${r.facts} facts, ${r.exceptions} exceptions, ${r.conclusion}`); await refresh(); }
    catch (e: any) { toast(e.message); } finally { setBusy(false); }
  };
  return (
    <div className="stack">
      <PageHead eyebrow="Intake" title="Ingestion" lede="Every source file, its owner, confidentiality and hash. Only Public documents can ever reach an external model." />
      <div className="grid g2">
        <div className={"card stack"} onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); setFile(e.dataTransfer.files[0] || null); }}
          style={{ borderStyle: "dashed", borderColor: drag ? "var(--brand)" : "var(--line-strong)" }}>
          <h2>Add a document</h2>
          <p className="small muted">PDF, XLSX or DOCX up to 64 MB. Files are quarantined (type check, active-content scan, page cap) and stored read-only. Only <b>Public</b> documents can ever be sent to an external model; policy and CME files are forced to Confidential.</p>
          <input type="file" accept=".pdf,.xlsx,.docx" onChange={(e) => setFile(e.target.files?.[0] || null)} aria-label="Choose file" />
          {file && <p className="small">Selected: <b>{file.name}</b> (kept if you switch tabs)</p>}
          <div className="grid g3">
            <label className="small">Owner<input value={owner} onChange={(e) => setOwner(e.target.value)} style={{ width: "100%" }} /></label>
            <label className="small">Confidentiality<select value={conf} onChange={(e) => setConf(e.target.value)} style={{ width: "100%" }}>{["Public", "Internal", "Confidential", "Restricted"].map((c) => <option key={c}>{c}</option>)}</select></label>
            <label className="small">Version date<input type="date" value={ver} onChange={(e) => setVer(e.target.value)} style={{ width: "100%" }} /></label>
          </div>
          <div className="row wrap"><button className="primary" onClick={upload} disabled={!file || busy || !can}>Upload to quarantine</button><button onClick={rerun} disabled={busy || !can}>Re-run pipeline</button></div>
        </div>
        <div className="card stack">
          <h2>Rejected at quarantine</h2>
          {run.rejected.length === 0 ? <p className="muted">None in this run.</p> : <ul>{run.rejected.map((r: any) => <li key={r.file}>{r.file}: {r.reason}</li>)}</ul>}
          <h3>Source hierarchy</h3>
          <p className="small muted">1 RHP · 2 exchange / issuer / BRLM filings · 3 anchor filing · 4 policy & CME · 5 snapshots & rating · 6 samples. Documents dated after the as-of date ({run.config.deal.as_of}) are excluded or flagged STALE.</p>
        </div>
      </div>
      <div className="card flush">
        <table><thead><tr><th>File</th><th>Type</th><th>Owner</th><th>Confidentiality</th><th>Version date</th><th className="num">Pages</th><th className="num">Rank</th><th>Use</th><th>SHA-256</th><th>Retrieved (UTC)</th></tr></thead>
          <tbody>{run.documents.map((d: any, i: number) => (
            <tr key={`${d.doc_id}-${i}`}><td><b>{d.filename}</b>{d.url && <div className="small"><a href={d.url} target="_blank" rel="noreferrer noopener">source</a></div>}</td><td>{d.doc_type}</td><td className="small">{d.source_owner}</td>
              <td><span className={`chip ${d.confidentiality === "Public" ? "pass" : "manual"}`}>{d.confidentiality}</span>{d.synthetic && <span className="badge-syn">SYNTHETIC</span>}</td>
              <td>{d.version_date || "–"}</td><td className="num">{d.pages ?? "–"}</td><td className="num">{d.hierarchy_rank}</td><td className="small">{d.use}</td>
              <td className="small" style={{ fontFamily: "var(--mono)" }} title={d.sha256}>{d.sha256.slice(0, 12)}…</td><td className="small">{d.retrieved_at ? d.retrieved_at.replace("T", " ").slice(0, 19) : "–"}</td></tr>
          ))}</tbody></table>
      </div>
    </div>
  );
}
