// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { useCallback, useEffect, useState } from "react";
import { Frame } from "@/components/Frame";
import { useSession } from "@/components/Session";
import { ErrorState, Loading, PageHead } from "@/components/ui";
import { api, download } from "@/lib/api";

type Version = { sha256: string; data_version: string; as_of_date?: string; confidentiality?: string; synthetic?: boolean;
  approved_by?: string | null; uploaded_by?: string; role?: string; uploaded_at?: string; warnings?: string[]; current?: boolean };
type Current = { version: string; as_of_date?: string; synthetic: boolean; confidentiality: string; approved_by: string | null;
  source_document?: string; sha256: string;
  limits: { limit_id: string; description: string; threshold: string; unit: string; clause_ref: string; applies_to: string }[];
  cme: { key: string; limit_inr: string | null; utilised_inr: string; headroom_inr: string | null }[];
  exposures: { type: string; name: string; limit_inr: string | null; existing_inr: string; note?: string }[] };
type Internal = { origin: { origin: string; version?: string; warnings?: string[] }; current: Current | null; versions: Version[]; never_sent_to_models: boolean };

const cr = (v: string | null) => (v == null ? "—" : (Number(v) / 1e7).toLocaleString("en-IN", { maximumFractionDigits: 2 }));
const human = (k: string) => k.replace(/_/g, " ");

/** The bank's internal data (limits, exposures, CME): Restricted roles only; every read and change is in the audit log. */
export default function InternalDataPage() {
  return <Frame><InternalData /></Frame>;
}

function InternalData() {
  const { user } = useSession();
  const [d, setD] = useState<Internal | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const load = useCallback(() => { api<Internal>("/api/internal").then(setD).catch((e) => setErr(String(e.message || e))); }, []);
  useEffect(load, [load]);
  const canUpload = user?.role === "reviewer" || user?.role === "approver";
  const canPromote = user?.role === "approver";
  const upload = async () => {
    if (!file) return;
    setBusy(true); setMsg(null);
    try {
      const fd = new FormData(); fd.append("file", file);
      const e = await api<Version>("/api/internal", { method: "POST", body: fd });
      setMsg(`Version ${e.data_version} validated and made current.`); setFile(null); load();
    } catch (e: any) { setMsg(`Not saved: ${e.message || e}`); } finally { setBusy(false); }
  };
  const promote = async (sha: string) => {
    setBusy(true); setMsg(null);
    try { const e = await api<Version>(`/api/internal/${sha}/current`, { method: "POST" }); setMsg(`Version ${e.data_version} is current again.`); load(); }
    catch (e: any) { setMsg(`Not changed: ${e.message || e}`); } finally { setBusy(false); }
  };
  const head = (
    <PageHead title="Internal data" purpose="The bank's limits, exposures and capital-market headroom that the policy checks read. Restricted: never sent to a model; every view and change is in the audit log.">
      <button className="btn" onClick={() => download("/api/internal/template", "tathya_internal_data_template.xlsx")}>Blank template</button>
    </PageHead>
  );
  if (err) return <div className="page">{head}<ErrorState msg={err} /></div>;
  if (!d) return <div className="page">{head}<Loading rows={8} /></div>;
  const c = d.current;
  return (
    <div className="page" data-testid="internal-data">
      {head}
      {c?.synthetic && <div className="banner warn" role="status"><span className="chip cond">SYNTHETIC</span><span><b>Not AU Bank data.</b> {c.source_document}</span></div>}
      {c && !c.approved_by && <div className="banner info" role="status"><span>No approver is named in this workbook, so its limits are not shown as approved.</span></div>}
      {msg && <div className="banner info" role="status"><span>{msg}</span></div>}
      {!c && <p className="small muted">No internal data version is loaded ({d.origin.origin}).</p>}
      {c && (
        <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1.4fr) minmax(0, 1fr)", alignItems: "start" }}>
          <section className="card" aria-labelledby="lim-h">
            <div className="card-h"><h2 id="lim-h">Limits · {c.version}</h2><span className="xs muted">as of {c.as_of_date || "—"} · {c.confidentiality}</span></div>
            <table>
              <thead><tr><th>Limit</th><th className="r">Threshold</th><th>Clause</th></tr></thead>
              <tbody>{c.limits.map((l) => <tr key={l.limit_id}><td>{l.description}<div className="xs muted">{l.limit_id} · {l.applies_to}</div></td>
                <td className="r num">{l.unit === "INR" ? `₹${cr(l.threshold)} cr` : `${l.threshold}${l.unit === "%" ? "%" : l.unit && l.unit !== "rating" ? ` ${l.unit}` : ""}`}</td>
                <td className="small">{l.clause_ref}</td></tr>)}</tbody>
            </table>
          </section>
          <div className="stack">
            <section className="card" aria-labelledby="cme-h">
              <div className="card-h"><h2 id="cme-h">Capital-market exposure, ₹ cr</h2></div>
              <table>
                <thead><tr><th>Book</th><th className="r">Limit</th><th className="r">Used</th><th className="r">Headroom</th></tr></thead>
                <tbody>{c.cme.map((x) => <tr key={x.key}><td>{human(x.key)}</td><td className="r num">{cr(x.limit_inr)}</td><td className="r num">{cr(x.utilised_inr)}</td><td className="r num">{cr(x.headroom_inr)}</td></tr>)}</tbody>
              </table>
            </section>
            {c.exposures.length > 0 && (
              <section className="card" aria-labelledby="exp-h">
                <div className="card-h"><h2 id="exp-h">Existing exposures, ₹ cr</h2></div>
                <table>
                  <thead><tr><th>Name</th><th className="r">Limit</th><th className="r">Existing</th></tr></thead>
                  <tbody>{c.exposures.map((x, i) => <tr key={i}><td>{x.name}<div className="xs muted">{human(x.type)}{x.note ? ` · ${x.note}` : ""}</div></td><td className="r num">{cr(x.limit_inr)}</td><td className="r num">{cr(x.existing_inr)}</td></tr>)}</tbody>
                </table>
              </section>
            )}
          </div>
        </div>
      )}
      <section className="card" aria-labelledby="ver-h" style={{ marginTop: 16 }}>
        <div className="card-h"><h2 id="ver-h">Versions</h2><span className="xs muted">{d.versions.length} uploaded · current: {d.origin.version || d.origin.origin}</span></div>
        <div className="card-b stack">
          {d.versions.length === 0 && <p className="small muted">No uploaded versions yet; the policy checks read the {d.origin.origin}.</p>}
          {d.versions.length > 0 && (
            <table>
              <thead><tr><th>Version</th><th>As of</th><th>Uploaded</th><th>SHA-256</th><th /></tr></thead>
              <tbody>{[...d.versions].reverse().map((v) => (
                <tr key={v.sha256}>
                  <td>{v.data_version}{v.synthetic && <span className="chip cond" style={{ marginLeft: 6 }}>SYNTHETIC</span>}{v.current && <span className="chip pass" style={{ marginLeft: 6 }}>current</span>}</td>
                  <td className="num">{v.as_of_date || "—"}</td>
                  <td className="small">{v.uploaded_by} ({v.role}) · {v.uploaded_at?.replace("T", " ").replace("+00:00", " UTC")}</td>
                  <td><code className="xs">{v.sha256.slice(0, 12)}</code></td>
                  <td>{canPromote && !v.current && <button className="btn sm" disabled={busy} onClick={() => promote(v.sha256)}>Make current</button>}</td>
                </tr>))}</tbody>
            </table>
          )}
          {canUpload ? (
            <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
              <label className="small" htmlFor="internal-file">New version (the template, filled in):</label>
              <input id="internal-file" type="file" accept=".xlsx" onChange={(e) => setFile(e.target.files?.[0] || null)} />
              <button className="btn primary sm" disabled={!file || busy} onClick={upload}>{busy ? "Validating…" : "Validate and upload"}</button>
            </div>
          ) : <p className="xs muted">Reviewers and approvers upload new versions; approvers can make an earlier one current again.</p>}
        </div>
      </section>
    </div>
  );
}
