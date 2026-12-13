// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { srcLabel } from "@/components/Facts";
import { Field, Modal } from "@/components/Modal";
import Productivity from "@/components/Productivity";
import { useRun } from "@/components/RunContext";
import { useSession } from "@/components/Session";
import { Status } from "@/components/Status";
import { Details, ErrorState, Loading, PageHead } from "@/components/ui";
import { api, download, markSeen, rq } from "@/lib/api";
import { invalidateRun, useAudit, useRunQuery } from "@/lib/store";
import { useQueryClient } from "@tanstack/react-query";

const KIND: Record<string, string> = { extracted: "First draft", correct: "Corrected", mark_na: "Marked N.A.", resolve: "Resolved" };
const ACTION: Record<string, string> = {
  "review:correct": "Corrected", "review:mark_na": "Marked N.A.", "review:resolve": "Resolved", "review:accept": "Confirmed",
  "review:approve": "Approved", "review:comment": "Comment", "review:section_status": "Section status", "review:narrative": "Edited narrative",
  "review:timing": "Timing", "review:suggest": "Model answer queued", regenerate_outputs: "Regenerated", run_complete: "Draft created",
  ingest: "Ingested", exclude: "Excluded", llm_pass: "Model pass", document_registered: "Document registered", snapshot_added: "Snapshot added", snapshot_approved: "Snapshot approved",
};
type F = "all" | "corrections" | "resolutions" | "approvals" | "system";
const FILT: [F, string, (e: any) => boolean][] = [
  ["all", "All", () => true],
  ["corrections", "Corrections", (e) => ["review:correct", "review:mark_na", "review:accept", "review:narrative"].includes(e.action)],
  ["resolutions", "Resolutions", (e) => e.action === "review:resolve"],
  ["approvals", "Approvals", (e) => ["review:approve", "review:section_status"].includes(e.action) || (e.action === "review:comment" && e.subject === "approval_request")],
  ["system", "System", (e) => !String(e.actor).startsWith("user:")],
];
const short = (v: any): string => {
  if (v == null) return "—";
  if (typeof v !== "object") return String(v).slice(0, 60);
  if (Array.isArray(v)) return `${v.length} item${v.length === 1 ? "" : "s"}`;
  if ("version" in v && Array.isArray(v.files)) return `v${v.version} · ${v.files.length} files`;
  if ("value" in v) return short(v.value);
  const k = Object.keys(v);
  return k.length <= 2 ? k.map((x) => `${x}: ${typeof v[x] === "object" ? "…" : v[x]}`).join(", ").slice(0, 60) : `${k.length} fields`;
};
const hhmm = (t: string) => { const d = new Date(t); return `${d.toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "Asia/Kolkata" })}, ${d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false, timeZone: "Asia/Kolkata" })}`; };

function Diff({ a, b, onClose }: { a: number; b: number; onClose: () => void }) {
  const { runId } = useRun();
  const A = useRunQuery(runId, a), B = useRunQuery(runId, b);
  const rows = useMemo(() => {
    if (!A.data || !B.data) return null;
    const out: [string, string, string, string][] = [];
    for (const [id, f] of Object.entries<any>(B.data.facts)) { const o = A.data.facts[id]; if (String(o?.value) !== String(f.value)) out.push(["Field", f.field_name, short(o?.value), short(f.value)]); }
    const am = new Map<string, any>(A.data.metrics.map((m: any) => [m.metric_id, m]));
    for (const m of B.data.metrics) { const o = am.get(m.metric_id); if (o?.display !== m.display) out.push(["Calculation", m.metric, o?.display ?? "—", m.display]); }
    const at = new Map<string, any>(A.data.policy.tests.map((t: any) => [t.rule_id, t]));
    for (const t of B.data.policy.tests) { const o = at.get(t.rule_id); if (o?.status !== t.status || o?.actual !== t.actual) out.push(["Policy check", t.rule, `${o?.status ?? "—"} · ${o?.actual ?? ""}`, `${t.status} · ${t.actual}`]); }
    const ae = new Map<string, any>(A.data.exceptions.map((e: any) => [e.exc_id, e]));
    for (const e of B.data.exceptions) if (ae.get(e.exc_id)?.status !== e.status) out.push(["Exception", e.exc_id, ae.get(e.exc_id)?.status ?? "—", e.status]);
    return out;
  }, [A.data, B.data]);
  return (
    <Modal title={`Compare v${a} → v${b}`} onClose={onClose} width={860}>
      {!rows ? <Loading rows={4} /> : rows.length === 0 ? <p className="small">No field, calculation, policy check or exception differs between these versions.</p> : (
        <>
          <p className="small muted">Calculations and policy checks are compared as derived for each version; a version whose calculations were not regenerated shows the earlier results (STALE).</p>
          <table data-testid="diff"><thead><tr><th>Kind</th><th>Item</th><th className="r">v{a}</th><th className="r">v{b}</th></tr></thead>
            <tbody>{rows.map((r, i) => <tr key={i}><td className="small muted">{r[0]}</td><td>{r[1]}</td><td className="r num muted">{r[2]}</td><td className="r num"><b>{r[3]}</b></td></tr>)}</tbody></table>
        </>
      )}
    </Modal>
  );
}

export default function Audit() {
  const { run, runId, error, href, setView, view } = useRun();
  const { user, toast } = useSession();
  const qc = useQueryClient();
  const audit = useAudit(runId);
  const [ev, setEv] = useState<any>(null);
  const [filter, setFilter] = useState<F>("all");
  const [q, setQ] = useState("");
  const [hash, setHash] = useState("");
  const [cmp, setCmp] = useState<[number, number] | null>(null);
  const [appr, setAppr] = useState(false);
  const [why, setWhy] = useState("Draft fit for IC circulation");
  const [busy, setBusy] = useState(false);
  useEffect(() => { setHash(window.location.hash.slice(1)); markSeen(runId, "history"); }, [runId]);
  useEffect(() => { api("/api/metrics/eval").then(setEv).catch(() => setEv({})); }, []);
  useEffect(() => { if (hash) setTimeout(() => document.getElementById(hash)?.scrollIntoView({ block: "start" }), 150); }, [hash, run]);
  if (error) return <ErrorState msg={error} />;
  if (!run) return <Loading rows={8} />;
  const st = run.state;
  const A = audit.data;
  const fn = FILT.find(([k]) => k === filter)![2];
  const items = ((A?.items || []) as any[]).filter((e) => fn(e) && (!q || JSON.stringify(e).toLowerCase().includes(q.toLowerCase())));
  const isRef = ev?.deal && ev.deal === run.config?.deal?.id;
  const makers: string[] = st.makers || [];
  const reviewers = ((A?.items || []) as any[]).filter((e) => e.action === "review:section_status" && e.after === "reviewed").map((e) => e.actor.replace("user:", ""));
  const requested = ((A?.items || []) as any[]).find((e) => e.action === "review:comment" && e.subject === "approval_request");
  const amMaker = makers.includes(user!.user);
  const canApprove = user!.role === "approver" && !amMaker && !st.approval && !view;
  const whyNot = view ? "Viewing an earlier version" : user!.role !== "approver" ? "Approver role only" : amMaker ? "You edited or reviewed this run (maker ≠ checker)" : st.approval ? `v${st.approval.version} already approved` : "";
  const approve = async () => {
    setBusy(true);
    try { const r = await api(rq("/api/approve", runId), { method: "POST", json: { reason: why.trim(), version: st.version } }); toast(`Version ${r.run_version} approved`); setAppr(false); invalidateRun(qc, runId); }
    catch (e: any) { toast(e.message); } finally { setBusy(false); }
  };
  const versions = [...st.versions].reverse();
  const src = (e: any) => {
    const f = run.facts[e.subject];
    if (f?.source?.page) return <Link className="src" href={href(`/evidence?f=${encodeURIComponent(e.subject)}`)}>{srcLabel(run, f)}</Link>;
    return e.source_file ? <span className="xs muted">{e.source_file}{e.page_or_section && !String(e.page_or_section).startsWith("RUN-") ? ` · ${e.page_or_section}` : ""}</span> : "—";
  };
  return (
    <div className="page">
      <PageHead title="Review & audit" purpose="Who changed what, from which page, and why. Source data is never overwritten; every change is a new version.">
        <button className="btn" onClick={() => download("/api/audit/export.csv", "audit_trail.csv").catch((e) => toast(e.message))}>Export audit log (CSV)</button>
        <button className="btn primary" onClick={() => setAppr(true)} disabled={!canApprove} title={whyNot || undefined} data-testid="approve">Approve v{st.version} for IC</button>
      </PageHead>
      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 0.75fr) minmax(0, 1.75fr)", alignItems: "start" }}>
        <div className="stack">
          <section className="card" id="approval" aria-labelledby="ap-h">
            <div className="card-h"><h2 id="ap-h">Approval</h2></div>
            <div className="card-b stack">
              <dl className="stack tight" data-testid="roles">
                <div className="row"><dt>Maker</dt><dd className="right row">{makers.filter((m) => !reviewers.includes(m)).join(", ") || "—"} {requested ? <span className="chip pass">SUBMITTED</span> : makers.length ? <span className="chip nf">EDITING</span> : null}</dd></div>
                <div className="row"><dt>Checker</dt><dd className="right row">{[...new Set(reviewers)].join(", ") || "—"} {reviewers.length ? <span className="chip pass">REVIEWED</span> : <span className="chip nf">PENDING</span>}</dd></div>
                <div className="row"><dt>Approver</dt><dd className="right row">{st.approval ? <>{st.approval.by} <span className="chip pass">APPROVED v{st.approval.version}</span></> : <span className="chip rev">PENDING</span>}</dd></div>
              </dl>
              <p className="small muted">Anyone who corrected, resolved, confirmed, edited a narrative or marked a section reviewed on this run cannot approve it. Enforced by the server (403 &ldquo;maker-checker&rdquo;), not just this screen.</p>
              {whyNot && !st.approval && user!.role === "approver" && <p className="small">{whyNot}.</p>}
              {run.policy.blocked && <p className="xs muted">The policy conclusion is BLOCKED: approval releases the draft for IC circulation; the recommendation stays with the Investment Committee.</p>}
            </div>
          </section>
          <section className="card" aria-labelledby="ver-h" id="versions">
            <div className="card-h"><h2 id="ver-h">Versions</h2></div>
            <table><tbody>
              {versions.map((v: any) => (
                <tr key={v.version} className={v.version === st.version ? "sel" : undefined}>
                  <td style={{ width: 90 }}><b>v{v.version}</b>{v.version === st.current_version && <div className="xs muted">current</div>}{(st.approved_versions || []).includes(v.version) && <div><span className="chip pass">APPROVED</span></div>}</td>
                  <td className="small">{KIND[v.kind] || v.kind}{v.subject && <> · {run.facts[v.subject]?.field_name || v.subject}</>}
                    <div className="xs muted">{v.at ? hhmm(v.at) : ""} · {v.user}</div></td>
                  <td className="r">{v.version === st.version ? <span className="xs muted">on screen</span> : <button className="btn sm" onClick={() => setView(v.version === st.current_version ? null : v.version)}>View</button>}</td>
                </tr>
              ))}
            </tbody></table>
            {st.current_version > 1 && <div className="card-f"><button className="btn sm" onClick={() => setCmp([st.current_version - 1, st.current_version])} data-testid="compare">Compare v{st.current_version - 1} → v{st.current_version}</button>
              {st.current_version > 2 && <button className="btn sm ghost" onClick={() => setCmp([1, st.current_version])}>v1 → v{st.current_version}</button>}</div>}
          </section>
        </div>
        <section className="card" aria-labelledby="log-h" id="events">
          <div className="card-h">
            <h2 id="log-h">Audit log</h2>
            <span className="sub">{A ? <>{A.items.length} events for this run · {A.intact ? <span style={{ color: "var(--pass)" }} data-testid="chain">chain intact</span> : <span style={{ color: "var(--fail)" }} data-testid="chain">chain BROKEN at #{A.broken_at}</span>}</> : "…"}</span>
            <div className="actions" role="group" aria-label="Filter events">
              {FILT.map(([k, l]) => <button key={k} className="fchip" aria-pressed={filter === k} onClick={() => setFilter(k)}>{l}</button>)}
            </div>
          </div>
          <div className="card-b" style={{ paddingBottom: 0 }}><input type="search" placeholder="Search field, user, reason…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search events" style={{ width: 280 }} /></div>
          {!A ? <div className="card-b"><Loading rows={6} /></div> : (
            <div style={{ maxHeight: "70vh", overflow: "auto" }}>
              <table data-testid="audit-log" style={{ tableLayout: "fixed", minWidth: 0 }}>
                <colgroup><col style={{ width: 70 }} /><col style={{ width: 64 }} /><col style={{ width: 92 }} /><col style={{ width: 112 }} /><col style={{ width: 104 }} /><col style={{ width: 64 }} /><col style={{ width: 92 }} /><col /><col style={{ width: 40 }} /></colgroup>
                <thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Field / object</th><th>Source</th><th className="r">Before</th><th className="r">After</th><th>Rationale</th><th>Ver.</th></tr></thead>
                <tbody>
                  {items.slice(0, 300).map((e) => (
                    <tr key={e.seq}>
                      <td className="num nowrap small" title={hhmm(e.timestamp)}>{hhmm(e.timestamp).split(", ")[1]}</td>
                      <td className="small">{String(e.actor).startsWith("user:") ? String(e.actor).slice(5) : "System"}</td>
                      <td className="small">{ACTION[e.action] || e.action}</td>
                      <td className="small" style={{ overflowWrap: "anywhere" }}>{e.subject === "approval_request" ? "Approval request" : run.facts[e.subject]?.field_name || (e.action === "ingest" && e.source_file) || e.subject || "—"}</td>
                      <td>{e.action === "ingest" ? "—" : src(e)}</td>
                      <td className="r num small muted" style={{ overflowWrap: "anywhere" }}>{e.action === "ingest" ? "—" : short(e.before)}</td>
                      <td className="r num small" style={{ overflowWrap: "anywhere" }}><b>{["ingest", "exclude", "run_complete", "review:comment"].includes(e.action) ? "—" : short(e.after)}</b></td>
                      <td className="small" style={{ overflowWrap: "anywhere" }}>{(e.action === "review:comment" ? String(e.after ?? "") : e.reason || "—").replace(/run RUN-\S+/g, "this run").slice(0, 160)}</td>
                      <td className="num small" title="run version this event belongs to">v{/ v(\d+)$/.exec(e.page_or_section || "")?.[1] ?? e.version}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {items.length > 300 && <p className="xs muted" style={{ padding: 12 }}>Showing the newest 300 of {items.length}; Export CSV has them all.</p>}
              {items.length === 0 && <div className="empty"><b>No events match.</b></div>}
            </div>
          )}
          {A && <div className="card-f xs muted num">Hash chain: {A.events} events in total · head {String(A.head).slice(0, 16)}… · editing or deleting any event breaks every later hash.</div>}
        </section>
      </div>

      <Details summary="Details: evaluation on the gold set" open={hash === "evaluation"} id="evaluation">
        {!isRef ? <p className="small">No gold labels exist for this RHP, so its accuracy has not been measured. The evaluation below is for the reference deal only.</p> : null}
        {ev?.extraction ? (
          <div className="stack small">
            <p><b>{(ev.extraction.accuracy * 100).toFixed(1)}%</b> of {ev.extraction.n} gold-labelled fields correct on the reference deal ({ev.extraction.correct}/{ev.extraction.n}); critical {ev.extraction.critical_correct}/{ev.extraction.critical_n}; page right when the value is right {(ev.extraction.page_correct_given_value_correct * 100).toFixed(1)}%. Gold labels are team-made, not the organiser&apos;s answer key.</p>
            {ev.extraction.misses?.length > 0 && (
              <table><thead><tr><th>Missed field</th><th>Expected</th><th>Got</th></tr></thead>
                <tbody>{ev.extraction.misses.map((m: any) => (
                  <tr key={m.field_id}><td>{isRef && run.facts[m.field_id] ? <Link href={href(`/evidence?f=${m.field_id}`)}>{m.field_id}</Link> : m.field_id}</td>
                    <td>{(m.expected || []).join(", ")}</td><td className="muted">{String(m.got).slice(0, 160)}</td></tr>))}</tbody></table>
            )}
            <p className="muted">Full results, including the locked held-out sets: eval/report.md.</p>
          </div>
        ) : <Loading />}
      </Details>

      <Details summary="Details: productivity and the team time study" open={hash === "productivity"} id="productivity">
        <Productivity />
      </Details>
      {cmp && <Diff a={cmp[0]} b={cmp[1]} onClose={() => setCmp(null)} />}
      {appr && (
        <Modal title={`Approve version ${st.version} for IC`} onClose={() => setAppr(false)}
          footer={<><button className="btn" onClick={() => setAppr(false)}>Cancel</button><button className="btn primary" onClick={approve} disabled={busy || why.trim().length < 5} data-testid="approve-confirm">{busy ? "Approving…" : "Approve"}</button></>}>
          <p className="small muted">Approves version {st.version} as on screen. Outputs built afterwards are stamped with this approval.</p>
          <Field label="Reason"><input value={why} onChange={(e) => setWhy(e.target.value)} /></Field>
        </Modal>
      )}
    </div>
  );
}
