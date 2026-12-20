// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Field, Modal } from "@/components/Modal";
import { useRun } from "@/components/RunContext";
import { useSession } from "@/components/Session";
import { Status } from "@/components/Status";
import { Empty, ErrorState, Loading, PageHead } from "@/components/ui";
import { api, rq } from "@/lib/api";
import { day } from "@/lib/format";
import { keys, useDocuments, useExceptions, useSnapshots } from "@/lib/store";

const TYPE: Record<string, string> = {
  rhp: "RHP", rhp_copy: "RHP (copy)", prospectus: "Prospectus", abridged_prospectus: "Abridged prospectus",
  exchange_notice: "Exchange notice", exchange_filing: "Exchange filing", price_band_ad: "Price band ad",
  basis_of_allotment_ad: "Basis of allotment", post_listing_disclosure: "Post-listing disclosure",
  nse_snapshot: "NSE snapshot", anchor_filing: "Anchor allocation", investment_policy: "Investment Policy",
  cme_summary: "Exposure summary", rating_rationale: "Rating rationale", public_snapshot: "Public snapshot",
  problem_statement: "Problem statement", ic_note_template: "Output template", ipo_working_template: "Output template", other: "Other",
};
const RANK_TEXT: Record<number, string> = {
  1: "RHP", 2: "Exchange, issuer or lead-manager filings and advertisements", 3: "Anchor filing",
  4: "Investment Policy and internal exposure", 5: "Rating rationales and approved public snapshots",
  6: "Previous notes and workings", 9: "Everything else",
};
const USE: Record<string, string> = {
  integrity_check: "checksum match only", post_decision_reference: "after the decision date: not used",
  post_decision_excluded: "after the decision date: excluded", secondary: "secondary", primary_for_anchor: "anchor source",
};

type Filter = "all" | "offer" | "internal" | "templates";

function sha(s?: string) { return s && s !== "•••" ? `${s.slice(0, 4)}…${s.slice(-4)}` : "•••"; }
function when(iso?: string) {
  if (!iso) return "—";
  const d = new Date(iso);
  return `${day(iso).replace(/ \d{4}$/, "")}, ${d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" })} IST`;
}
function age(h: number) { return h < 48 ? `${Math.round(h)} h` : `${Math.round(h / 24)} d`; }

function Parse({ d }: { d: any }) {
  const p = d.parse;
  if (/\.xlsx$/i.test(d.filename)) return <span className="chip pass">TABLE</span>;
  if (/\.docx$/i.test(d.filename)) return <span className="chip pass">TEMPLATE</span>;
  if (!p) return <span className="xs muted">not parsed</span>;
  return (
    <span className="row" style={{ gap: 4, flexWrap: "wrap" }}>
      {p.text > 0 && <span className="chip pass">TEXT {p.text}</span>}
      {p.ocr > 0 && <span className="chip cond">OCR {p.ocr}</span>}
      {p.empty > 0 && <span className="chip nf" title="pages with no text (blank or image only)">EMPTY {p.empty}</span>}
      {p.low_confidence_ocr > 0 && <span className="xs muted">{p.low_confidence_ocr} low-conf.</span>}
    </span>
  );
}

function Conf({ c }: { c: string }) {
  return <span className={`chip ${c === "Restricted" ? "fail" : "outline"}`}>{c}</span>;
}

function UploadDialog({ onClose }: { onClose: () => void }) {
  const { runId } = useRun();
  const { toast } = useSession();
  const qc = useQueryClient();
  const [f, setF] = useState<File | null>(null);
  const [type, setType] = useState("exchange_filing");
  const [owner, setOwner] = useState("");
  const [conf, setConf] = useState("Public");
  const [date, setDate] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const go = async () => {
    if (!f) return setErr("Choose a file.");
    setBusy(true); setErr("");
    const fd = new FormData();
    fd.append("file", f); fd.append("doc_type", type); fd.append("source_owner", owner); fd.append("confidentiality", conf);
    if (date) fd.append("version_date", date);
    try {
      const r = await api(rq("/api/documents", runId), { method: "POST", body: fd });
      toast(`${r.filename} registered · ${r.doc_id}`);
      qc.invalidateQueries({ queryKey: keys.documents(runId) });
      onClose();
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <Modal title="Upload documents" onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" onClick={go} disabled={busy}>{busy ? "Checking…" : "Register"}</button></>}>
      <p className="small muted">PDF, XLSX or DOCX. Each file is checked by content (not its name), stored read-only by checksum and audited. This run&apos;s extraction is not changed: a new appraisal is a new run.</p>
      <Field label="File"><input type="file" accept=".pdf,.xlsx,.docx" onChange={(e) => setF(e.target.files?.[0] || null)} /></Field>
      <div className="grid g2">
        <Field label="Type">
          <select value={type} onChange={(e) => setType(e.target.value)}>
            {["exchange_filing", "exchange_notice", "price_band_ad", "anchor_filing", "rating_rationale", "public_snapshot", "investment_policy", "cme_summary", "other"]
              .map((k) => <option key={k} value={k}>{TYPE[k]}</option>)}
          </select>
        </Field>
        <Field label="Confidentiality">
          <select value={conf} onChange={(e) => setConf(e.target.value)}>{["Public", "Internal", "Confidential", "Restricted"].map((c) => <option key={c}>{c}</option>)}</select>
        </Field>
        <Field label="Source owner"><input value={owner} onChange={(e) => setOwner(e.target.value)} placeholder="e.g. NSE, BRLM, AU Treasury" /></Field>
        <Field label="Version date"><input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
      </div>
      {err && <p className="err" role="alert">{err}</p>}
    </Modal>
  );
}

function SnapshotDialog({ onClose, preset }: { onClose: () => void; preset?: { source: string; captures: string } }) {
  const { runId } = useRun();
  const { toast } = useSession();
  const qc = useQueryClient();
  const [f, setF] = useState<File | null>(null);
  const [source, setSource] = useState(preset?.source || "");
  const [captures, setCaptures] = useState(preset?.captures || "");
  const [at, setAt] = useState("");
  const [stat, setStat] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const go = async () => {
    if (!f || !at) return setErr("Attach the capture and say when it was retrieved.");
    setBusy(true); setErr("");
    const fd = new FormData();
    fd.append("file", f); fd.append("source", source); fd.append("captures", captures);
    fd.append("retrieved_at", new Date(at).toISOString()); fd.append("static", String(stat));
    try {
      const r = await api(rq("/api/snapshots", runId), { method: "POST", body: fd });
      toast(`${r.snap_id} added · waits for a second person to approve it`);
      qc.invalidateQueries({ queryKey: keys.snapshots(runId) });
      onClose();
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <Modal title={preset ? "Refresh snapshot" : "Add snapshot"} onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" onClick={go} disabled={busy}>{busy ? "Checking…" : "Add snapshot"}</button></>}>
      <p className="small muted">A saved capture (PDF) of changeable public data, with the time it was taken. TATHYA does not fetch live pages: a person captures the page and a second person approves it before it can be used.</p>
      <Field label="Capture file"><input type="file" accept=".pdf,.xlsx" onChange={(e) => setF(e.target.files?.[0] || null)} /></Field>
      <Field label="Source"><input value={source} onChange={(e) => setSource(e.target.value)} placeholder="NSE · issue information" /></Field>
      <Field label="What it captures"><input value={captures} onChange={(e) => setCaptures(e.target.value)} placeholder="lot size, dates, price band" /></Field>
      <Field label="Retrieved at (your local time)"><input type="datetime-local" value={at} onChange={(e) => setAt(e.target.value)} /></Field>
      <label className="row small"><input type="checkbox" checked={stat} onChange={(e) => setStat(e.target.checked)} /> Static (a printed advertisement or filing that does not change, so it never goes stale)</label>
      {err && <p className="err" role="alert">{err}</p>}
    </Modal>
  );
}

export default function Documents() {
  const { runId, run, error } = useRun();
  const { user, toast } = useSession();
  const qc = useQueryClient();
  const docs = useDocuments(runId);
  const snaps = useSnapshots(runId);
  const exc = useExceptions(runId, null);
  const [filter, setFilter] = useState<Filter>("all");
  const [dialog, setDialog] = useState<null | "upload" | "snapshot" | { source: string; captures: string }>(null);
  if (error || docs.error) return <ErrorState msg={error || (docs.error as Error).message} />;
  if (!run || !docs.data) return <Loading rows={9} />;
  const D = docs.data;
  const can = user!.role === "analyst" || user!.role === "reviewer";
  const canApprove = user!.role === "reviewer" || user!.role === "approver";
  const rows: any[] = [
    ...D.documents.map((d: any) => ({ ...d, group: d.confidentiality === "Public" ? "offer" : "internal" })),
    ...D.uploads.map((d: any) => ({ ...d, group: d.confidentiality === "Public" ? "offer" : "internal", uploaded: true })),
    ...D.templates.map((d: any) => ({ ...d, group: "templates" })),
  ];
  const shown = rows.filter((d) => filter === "all" || d.group === filter);
  const count = (g: Filter) => (g === "all" ? rows.length : rows.filter((d) => d.group === g).length);
  const staleExc = ((exc.data?.items || []) as any[]).filter((e) => e.kind === "stale" && e.status === "open");
  const S = snaps.data;
  const approve = async (id: string) => {
    try { await api(rq(`/api/snapshots/${id}/approve`, runId), { method: "POST" }); toast(`${id} approved for use`); qc.invalidateQueries({ queryKey: keys.snapshots(runId) }); }
    catch (e: any) { toast(e.message); }
  };
  return (
    <div className="page">
      <PageHead title="Documents & market snapshots" purpose="Every input is registered with its owner, confidentiality and checksum before anything is read from it.">
        <button className="btn" onClick={() => setDialog("snapshot")} disabled={!can} title={can ? undefined : "Analyst or reviewer"}>Add snapshot</button>
        <button className="btn primary" onClick={() => setDialog("upload")} disabled={!can} title={can ? undefined : "Analyst or reviewer"}>Upload documents</button>
      </PageHead>
      {D.masked && (
        <div className="banner info" role="status">
          <span>Restricted documents ({D.masked.restricted_documents.join(", ")}) are listed but their checksums, pages and the values computed from them are hidden for your role. Visible to: {D.masked.visible_to.join(", ")}.</span>
        </div>
      )}

      <section className="card" aria-labelledby="reg-h">
        <div className="card-h">
          <h2 id="reg-h">Document register</h2><span className="sub">{rows.length} files · source hierarchy rank shown left</span>
          <div className="actions" role="group" aria-label="Filter documents">
            {([["all", "All"], ["offer", "Offer documents"], ["internal", "Internal"], ["templates", "Templates"]] as [Filter, string][]).map(([k, l]) => (
              <button key={k} className="fchip" aria-pressed={filter === k} onClick={() => setFilter(k)}>{l} <span className="ct">{count(k)}</span></button>
            ))}
          </div>
        </div>
        <div style={{ overflowX: "auto" }}>
          <table data-testid="register">
            <thead><tr><th className="r">Rank</th><th>Document</th><th>Type</th><th>Version / date</th><th>Source owner</th><th>Confidentiality</th><th>Parsing</th><th>Checksum (SHA-256) · ingested</th></tr></thead>
            <tbody>
              {shown.map((d) => (
                <tr key={d.filename + (d.uploaded ? "u" : "")}>
                  <td className="r num">{d.hierarchy_rank ?? "—"}</td>
                  <td>
                    <b className="fname">{d.filename}</b>
                    <div className="xs muted">
                      {[d.doc_id, d.pages ? `${d.pages} pages` : null, d.synthetic ? "SYNTHETIC" : null, USE[d.use], d.uploaded ? `added by ${d.added_by} · not extracted in this run` : null].filter(Boolean).join(" · ")}
                    </div>
                  </td>
                  <td>{TYPE[d.doc_type] || d.doc_type}</td>
                  <td className="num">{d.version_date ? day(d.version_date) : "—"}</td>
                  <td>{d.source_owner}</td>
                  <td><Conf c={d.confidentiality} /></td>
                  <td><Parse d={d} /></td>
                  <td className="nowrap"><code title={d.sha256}>{sha(d.sha256)}</code>
                    <div className="xs muted num">{d.ingested_at ? when(d.ingested_at) : "—"}</div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <div className="grid" style={{ gridTemplateColumns: "minmax(0,1.4fr) minmax(0,1fr)", alignItems: "start" }}>
        <section className="card" id="snapshots" aria-labelledby="snap-h">
          <div className="card-h"><h2 id="snap-h">Market snapshots</h2><span className="sub">changeable data is used only from approved, time-stamped captures · STALE after {S?.stale_after_hours ?? 24} h</span></div>
          {staleExc.length > 0 && (
            <div className="card-b" style={{ borderBottom: "1px solid var(--line-2)" }}>
              <div className="banner warn"><span><b>{staleExc.length} value{staleExc.length > 1 ? "s" : ""} wait for a pre-decision source:</b> {staleExc.map((e) => run.facts[e.subject]?.field_name || e.subject).join(", ")}. Add the capture (for example the price-band advertisement), then a reviewer resolves the exception.</span></div>
            </div>
          )}
          {!S ? <div className="card-b"><div className="sk sk-line" /><div className="sk sk-line" /></div>
            : S.items.length === 0 ? (
              <Empty title="No market snapshots in this run.">Every value so far comes from filed documents, which do not change. Add a snapshot for data that does (subscription, market price, a newspaper price-band advertisement).</Empty>
            ) : (
              <table data-testid="snapshots">
                <thead><tr><th>Source</th><th>Captures</th><th>Retrieved</th><th>Age</th><th>Approved by</th><th /></tr></thead>
                <tbody>
                  {S.items.map((s: any) => (
                    <tr key={s.snap_id} style={s.superseded_by ? { opacity: 0.6 } : undefined}>
                      <td><b>{s.source}</b><div className="xs muted">{s.snap_id}{s.superseded_by ? ` · replaced by ${s.superseded_by}` : ""}</div></td>
                      <td>{s.captures}</td>
                      <td className="num nowrap">{when(s.retrieved_at)}</td>
                      <td>{s.static ? <span className="chip outline">static</span> : s.stale ? <span className="chip cond">{age(s.age_hours)} · STALE</span> : <span className="chip pass">{age(s.age_hours)}</span>}</td>
                      <td>{s.approved_by || <span className="muted">not yet (added by {s.added_by})</span>}</td>
                      <td className="r nowrap">
                        {!s.approved_by && canApprove && s.added_by !== user!.user && <button className="btn sm" onClick={() => approve(s.snap_id)}>Approve</button>}
                        {s.stale && !s.superseded_by && can && <button className="btn sm" onClick={() => setDialog({ source: s.source, captures: s.captures })}>Refresh</button>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
        </section>

        <section className="card" aria-labelledby="hier-h">
          <div className="card-h"><h2 id="hier-h">Source hierarchy</h2><span className="sub">used to rank, never to silently overwrite</span></div>
          <div className="card-b stack">
            <ol className="stack tight" style={{ listStyle: "none" }}>
              {(D.hierarchy as any[]).filter((h) => RANK_TEXT[h.rank]).map((h) => (
                <li key={h.rank}><b className="num" style={{ display: "inline-block", width: 18 }}>{h.rank}</b>{RANK_TEXT[h.rank]}{h.rank === 6 && <span className="muted"> (format reference only, never evidence)</span>}</li>
              ))}
            </ol>
            <p className="small muted">When two sources disagree on a material value, an exception is raised and a reviewer picks the value with a reason. A lower rank number is shown first; it is not a recommendation.</p>
          </div>
        </section>
      </div>
      {dialog === "upload" && <UploadDialog onClose={() => setDialog(null)} />}
      {dialog && dialog !== "upload" && <SnapshotDialog onClose={() => setDialog(null)} preset={dialog === "snapshot" ? undefined : dialog} />}
    </div>
  );
}
