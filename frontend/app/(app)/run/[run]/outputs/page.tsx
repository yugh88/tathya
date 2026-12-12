"use client";
import { useEffect, useState } from "react";
import { NoteSection } from "@/components/NoteSection";
import { useRun } from "@/components/RunContext";
import { useSession } from "@/components/Session";
import { Banner, Card, ErrorState, Loading, PageHead, StatusChip } from "@/components/ui";
import { StalePrompt, useRegenerate } from "@/components/Workspace";
import { api, download, markSeen, rq } from "@/lib/api";

const FILES: [RegExp, string][] = [[/^IC_Note/, "Investment committee note"], [/^IPO_Working/, "IPO working: data, calculations, policy tests"],
  [/^Exception_Report/, "Exception report"], [/^Audit_Trail/, "Audit trail with hash chain"]];
const FORMAT: Record<string, string> = { xlsx: "Excel", docx: "Word", pdf: "PDF", md: "Markdown" };
const kb = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`);

export default function Outputs() {
  const { run, runId, loading, error, refresh, q, view } = useRun();
  const { user, toast } = useSession();
  const regen = useRegenerate();
  const [note, setNote] = useState<any>(null);
  const [man, setMan] = useState<any>(null);
  const [sel, setSel] = useState(-1);
  const [busy, setBusy] = useState(false);
  const version = run?.state?.version;
  useEffect(() => {
    if (!run) return;
    api(q("/api/note")).then(setNote).catch(() => setNote(null));
    api(rq("/api/outputs", runId)).then(setMan).catch(() => setMan(null));
  }, [run?.state?.version, run?.state?.outputs_version, run?.review?.actions]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (run && window.location.hash) setTimeout(() => document.querySelector(window.location.hash)?.scrollIntoView({ block: "start" }), 80); }, [!!run]); // eslint-disable-line react-hooks/exhaustive-deps
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const st = run.state;
  const maker = (st.makers || []).includes(user!.user);
  const approve = async () => {
    setBusy(true);
    try { const r = await api(rq("/api/approve", runId), { method: "POST", json: { reason: "Draft fit for IC circulation", version: st.version } }); toast(`Version ${r.run_version} approved: ${r.reason}`); await refresh(); }
    catch (e: any) { toast(e.message); } finally { setBusy(false); }
  };
  const setStatus = async (name: string, status: string) => {
    try { await api(rq(`/api/sections/${encodeURIComponent(name)}/status`, runId), { method: "POST", json: { status } }); toast(`${name}: ${status}`); await refresh(); }
    catch (e: any) { toast(e.message); }
  };
  const secs: any[] = note?.sections || [];
  const c = note?.completeness;
  const rowOf = (n: string) => c?.rows.find((r: any) => r.section === n);
  const go = (k: number) => { setSel(k); document.getElementById("ic-note")?.scrollIntoView({ block: "start" }); };
  const canApprove = user?.role === "approver" && !maker && !st.approval && !view;
  const whyNot = view ? "Viewing an earlier version" : user?.role !== "approver" ? "Approver role only" : maker ? "You edited or reviewed this run (maker ≠ checker)" : st.approval ? "Already approved" : "";

  return (
    <div className="stack">
      <PageHead title="Outputs" purpose="Approve a version, then build the IPO Working, IC note, exception report and audit trail from it. Every file is stamped with the run ID and version it was built from." />
      <StalePrompt kind="outputs" />

      <Card id="approval" title="Approval" purpose="An approver who did not edit or review this run approves the version on screen (maker ≠ checker, enforced by the API)."
        actions={<button className="primary" onClick={approve} disabled={!canApprove || busy} title={whyNot || `Approve version ${st.version}`}>Approve version {st.version}</button>}>
        <div className="row wrap">
          {st.approval ? <StatusChip s="PASS" tag={`version ${st.version} approved by ${st.approval.by}, ${st.approval.at.slice(0, 16).replace("T", " ")} UTC`} />
            : <StatusChip s="MANUAL REVIEW" tag={`version ${st.version} not approved`} />}
          {(st.approved_versions || []).filter((v: number) => v !== st.version).length > 0 && <span className="small muted">Earlier approvals: {st.approved_versions.filter((v: number) => v !== st.version).map((v: number) => `v${v}`).join(", ")}</span>}
        </div>
        {whyNot && !st.approval && <p className="small muted">{whyNot}.</p>}
        {run.policy.blocked && <p className="small muted">The policy conclusion is BLOCKED: approval releases the draft for IC circulation only; the recommendation stays with the Investment Committee.</p>}
      </Card>

      <Card id="files" title="Generated files" purpose={man?.version ? <>Built from run <span className="tabular">{man.run_id}</span> · version {man.version} · {man.approval ? `approved by ${man.approval.by}` : "not approved"} · {man.built_at?.replace("T", " ").replace("Z", " UTC")}</> : "Not built yet for this run."}
        actions={<button onClick={regen.go} disabled={regen.busy || !regen.can || !!view}>{regen.busy ? "Regenerating…" : `Regenerate at version ${version}`}</button>} flush>
        {man?.files?.length ? (
          <table>
            <thead><tr><th>File</th><th>Contents</th><th>Format</th><th className="num">Size</th><th>Version</th></tr></thead>
            <tbody>{man.files.map((f: any) => (
              <tr key={f.name}>
                <td className="nowrap"><button className="linkish dl" onClick={() => { markSeen(runId, "download"); download(rq(`/api/outputs/${encodeURIComponent(f.name)}`, runId), f.name); }}>{f.name}</button></td>
                <td className="small muted">{FILES.find(([re]) => re.test(f.name))?.[1] || ""}</td>
                <td className="small">{FORMAT[f.name.split(".").pop() || ""] || ""}</td>
                <td className="num small tabular muted nowrap">{kb(f.bytes)}</td>
                <td>{man.version === st.current_version ? <span className="chip st pass mini">v{man.version}</span> : <span className="chip st stale mini">v{man.version} · STALE</span>}</td>
              </tr>))}</tbody>
          </table>
        ) : <p className="muted small pad">No stamped files yet. Regenerate to build them from version {version}.</p>}
      </Card>

      <Card id="ic-note" title="IC note" purpose={c ? `${secs.length} sections · ${c.items_populated}/${c.items_total} items populated · ${secs.filter((s) => s.status === "reviewed").length} reviewed by a reviewer` : "Loading…"}>
        {!note ? <Loading /> : sel === -1 ? (
          <table className="click-rows">
            <thead><tr><th className="num" style={{ width: 40 }}>#</th><th>Section</th><th className="num">Populated</th><th>Review</th></tr></thead>
            <tbody>{secs.map((s, i) => {
              const r = rowOf(s.name);
              return (
                <tr key={s.name} className="clickable" onClick={() => go(i)}>
                  <td className="num muted tabular">{i + 1}</td>
                  <td><button className="linkish" onClick={(e) => { e.stopPropagation(); go(i); }}>{s.name}</button></td>
                  <td className="num tabular">{r ? `${r.populated_items}/${r.items}` : "—"}</td>
                  <td>{s.human_only ? <span className="lab human">Human only</span> : <span className={`chip ${s.status === "reviewed" ? "pass" : s.status === "returned" ? "fail" : ""}`}>{s.status === "draft" ? "Draft" : s.status === "reviewed" ? "Reviewed" : "Returned"}</span>}</td>
                </tr>
              );
            })}</tbody>
          </table>
        ) : (
          <NoteSection key={sel} s={secs[sel]} i={sel} total={secs.length} row={rowOf(secs[sel].name)} policy={note.policy}
            user={user} setStatus={setStatus} go={(k: number) => go(k)} names={secs.map((s) => s.name)} readOnly={!!view} />
        )}
      </Card>
      {view && <Banner kind="info">Viewing version {view}: the IC note above shows that version; files are always the newest build.</Banner>}
    </div>
  );
}
