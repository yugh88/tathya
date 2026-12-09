"use client";
import { useEffect, useState } from "react";
import { useRun } from "@/components/RunContext";
import { ErrorState, Loading, PageHead } from "@/components/Shell";
import { api, blobUrl } from "@/lib/api";

export default function Note() {
  const { refresh, toast, user } = useRun();
  const [data, setData] = useState<any>(null);
  const [files, setFiles] = useState<any[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = () => { api("/api/note").then(setData).catch((e) => setErr(e.message)); api("/api/outputs").then(setFiles).catch(() => {}); };
  useEffect(load, []);
  if (err) return <ErrorState msg={err} />;
  if (!data) return <Loading />;
  const setStatus = async (name: string, status: string) => {
    try { await api(`/api/sections/${encodeURIComponent(name)}/status`, { method: "POST", json: { status } }); toast(`${name}: ${status}`); load(); }
    catch (e: any) { toast(e.message); }
  };
  const regen = async () => {
    setBusy(true);
    try { const r = await api("/api/regenerate", { method: "POST" }); setFiles(r.files); toast(`Regenerated ${r.files.length} files from run ${r.run_id}`); await refresh(); load(); }
    catch (e: any) { toast(e.message); } finally { setBusy(false); }
  };
  const approve = async () => {
    try { const r = await api("/api/approve", { method: "POST", json: { reason: "Draft fit for IC circulation" } }); toast(r.reason); await refresh(); }
    catch (e: any) { toast(e.message); }
  };
  const download = async (name: string) => {
    const u = await blobUrl(`/api/outputs/${encodeURIComponent(name)}`);
    const a = document.createElement("a"); a.href = u; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(u), 2000);
  };
  const c = data.completeness;
  return (
    <div className="stack">
      <PageHead eyebrow="Output" title="IC note builder">
        <span className="chip pass">{c.sections_populated}/{c.sections_system} sections · {c.item_populated_pct}% items</span>
        <div className="right row wrap">
          <button onClick={regen} disabled={busy || user?.role === "auditor"}>{busy ? "Regenerating…" : "Regenerate outputs"}</button>
          <button className="primary" onClick={approve} disabled={user?.role !== "approver"} title="Approver only; maker ≠ checker">Approve draft for IC</button>
        </div>
      </PageHead>
      <div className="card row wrap small">
        <span><span className="lab fact">Extracted fact</span>verbatim-verified, cited</span>
        <span><span className="lab calc">System calculation</span>Decimal engine</span>
        <span><span className="lab ai">System narrative</span>assembled from records, no new numbers</span>
        <span><span className="lab human">Human only</span>recommendation fields</span>
      </div>
      {files.length > 0 && (
        <div className="card"><h3>Generated files</h3><div className="row wrap">{files.map((f) => <button key={f.name} onClick={() => download(f.name)}>{f.name}</button>)}</div></div>
      )}
      {data.sections.map((s: any, i: number) => (
        <section key={s.name} className="card stack" aria-labelledby={"s" + i}>
          <div className="row wrap">
            <h2 id={"s" + i} style={{ margin: 0 }}>{i + 1}. {s.name}</h2>
            <span className={`chip ${s.status === "reviewed" ? "pass" : s.status === "returned" ? "fail" : ""}`}>{s.status}</span>
            {!s.human_only && (
              <div className="right row wrap">
                <button onClick={() => setStatus(s.name, "reviewed")} disabled={user?.role !== "reviewer"}>Mark reviewed</button>
                <button onClick={() => setStatus(s.name, "returned")} disabled={user?.role !== "reviewer"}>Return</button>
              </div>
            )}
          </div>
          {s.human_only ? (
            <div className="stack">
              <p><span className="lab human">Human only</span>{s.narrative[0]}</p>
              <div className="grid g2">{["Inputs for IC decision (subscribe / do not subscribe / partial)", "Amount & investor category", "Conditions / exit triggers", "Approved by (IC) & date"].map((l) => (
                <label key={l} className="small">{l}<input disabled placeholder="Completed by IC members outside the system" style={{ width: "100%" }} /></label>))}</div>
            </div>
          ) : (
            <>
              {s.facts.length > 0 && (
                <table><thead><tr><th>Item</th><th>Value</th><th>Source</th></tr></thead><tbody>
                  {s.facts.map((f: any) => (
                    <tr key={f.label}><td><span className="lab fact">Fact</span>{f.label}</td>
                      <td className="tabular" style={{ color: f.value == null ? "var(--fail)" : undefined, fontWeight: f.value == null ? 600 : undefined }}>{f.value == null ? "NOT FOUND" : String(f.value).slice(0, 220)}</td><td className="small">{f.source}</td></tr>))}
                </tbody></table>
              )}
              {(s.calcs.length > 0 || s.policy) && (
                <table><thead><tr><th>Metric</th><th className="num">Value</th><th>Formula</th></tr></thead><tbody>
                  {s.calcs.map((m: any) => <tr key={m.label}><td><span className="lab calc">Calc</span>{m.label}</td><td className="num"><b>{m.value ?? "n/a"}</b></td><td className="small muted">{m.formula}</td></tr>)}
                  {s.policy && data.policy.tests.map((t: any) => <tr key={t.rule_id}><td>{t.rule_id} {t.rule}</td><td className="num"><b>{t.status}</b></td><td className="small muted">{t.actual}</td></tr>)}
                </tbody></table>
              )}
              <div className="stack">{s.narrative.map((n: string, k: number) => <p key={k}><span className="lab ai">{s.observations ? "System observation – confirm" : "System narrative"}</span>{n}</p>)}</div>
            </>
          )}
        </section>
      ))}
    </div>
  );
}
