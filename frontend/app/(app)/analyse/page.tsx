// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { keys } from "@/lib/store";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Frame } from "@/components/Frame";
import { Field } from "@/components/Modal";
import { useSession } from "@/components/Session";
import { Progress, Status } from "@/components/Status";
import { Empty, PageHead } from "@/components/ui";
import { api, rq } from "@/lib/api";
import { fmtFact, issuerName } from "@/lib/format";

const LABEL: Record<string, string> = {
  register: "Register & checksum", parse: "Parse & OCR", locate: "Locate sections", extract: "Extract",
  verify: "Verify against the page", calculate: "Calculate", policy: "Policy checks", draft: "Draft outputs",
};
const secs = (n: number) => (n < 60 ? `${n.toFixed(n < 10 ? 1 : 0)} s` : `${Math.floor(n / 60)} m ${Math.round(n % 60)} s`);

function Upload({ onStarted }: { onStarted: (id: string) => void }) {
  const { user } = useSession();
  const [files, setFiles] = useState<File[]>([]);
  const [queued, setQueued] = useState<{ name: string; id?: string; err?: string }[]>([]);
  const [board, setBoard] = useState("mainboard");
  const [asOf, setAsOf] = useState("");
  const [conf, setConf] = useState("Public");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const can = user!.role === "analyst" || user!.role === "reviewer";
  const send = (f: File) => {
    const fd = new FormData(); fd.append("file", f); fd.append("board", board); fd.append("as_of", asOf); fd.append("confidentiality", conf);
    return api("/api/analyses", { method: "POST", body: fd });
  };
  const start = async () => {
    if (!files.length) return;
    setErr(null); setBusy(true);
    if (files.length === 1) {
      try { const j = await send(files[0]); onStarted(j.id); } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
      return;
    }
    // Batch: each file is checked and queued in turn; the server parses at most a few at once, the rest wait.
    const done: { name: string; id?: string; err?: string }[] = [];
    for (const f of files) {
      try { const j = await send(f); done.push({ name: f.name, id: j.id }); } catch (e: any) { done.push({ name: f.name, err: e.message }); }
      setQueued([...done]);
    }
    setBusy(false);
  };
  return (
    <section className="card" aria-labelledby="up-h">
      <div className="card-h"><h2 id="up-h">Upload the RHP</h2><span className="sub">PDF only, up to 64 MB and 1,200 pages; checked by content before anything is read</span></div>
      <div className="card-b stack">
        <div className="grid g4">
          <Field label="RHP (PDF)" hint="choose several for a batch"><input type="file" multiple accept="application/pdf,.pdf" onChange={(e) => { setFiles(Array.from(e.target.files || [])); setQueued([]); }} data-testid="rhp-file" /></Field>
          <Field label="Board"><select value={board} onChange={(e) => setBoard(e.target.value)}><option value="mainboard">Mainboard</option><option value="sme">SME</option></select></Field>
          <Field label="Appraisal as-of" hint="documents dated after this are excluded"><input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} /></Field>
          <Field label="Confidentiality"><select value={conf} onChange={(e) => setConf(e.target.value)}>{["Public", "Internal", "Confidential", "Restricted"].map((c) => <option key={c}>{c}</option>)}</select></Field>
        </div>
        {err && <p className="err" role="alert">{err}</p>}
        {queued.length > 0 && (
          <div role="status" data-testid="batch">
            <p className="small"><b>{queued.filter((q) => q.id).length} of {files.length} queued.</b> Each one appears on the <Link href="/">deal pipeline</Link> as it is read; at most a few are read at once.</p>
            <ul className="small">{queued.map((q) => <li key={q.name}>{q.name}: {q.id ? "queued" : <span className="err">{q.err}</span>}</li>)}</ul>
          </div>
        )}
        <p className="small muted">A new appraisal is a new run: existing appraisals are untouched. Only a Public RHP is given to the local model by default; nothing is sent to an external model. Limits and the proposal for an uploaded RHP are SYNTHETIC test values.</p>
      </div>
      <div className="card-f row"><span className="right" />
        <button className="btn primary" onClick={start} disabled={!files.length || !can || busy} title={can ? undefined : "Analyst or reviewer role only"} data-testid="start">{busy ? "Checking the files…" : files.length > 1 ? `Start ${files.length} appraisals` : "Start appraisal"}</button></div>
    </section>
  );
}

function FindButton({ runId, f, publicDoc }: { runId: string; f: any; publicDoc: boolean }) {
  const { user, toast } = useSession();
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const can = (user!.role === "analyst" || user!.role === "reviewer") && publicDoc && f.model_findable;
  const why = !publicDoc ? "Only a Public RHP can go to an external model" : !f.model_findable ? "The model path does not cover this field" : "Analyst or reviewer only";
  const go = async () => {
    setBusy(true);
    try { await api(rq(`/api/facts/${encodeURIComponent(f.field_id)}/find`, runId), { method: "POST" }); toast("Model answer queued for review"); qc.invalidateQueries({ queryKey: ["analysis-run", runId] }); }
    catch (e: any) { toast(e.message); } finally { setBusy(false); }
  };
  return <button className="btn sm" onClick={go} disabled={!can || busy || !!f.suggestion} title={can ? "Sends only this field's relevant public RHP pages; the answer goes to review with its quote, never auto-verified" : why}>{busy ? "Asking…" : f.suggestion ? "Answer queued" : "Search with model"}</button>;
}

export default function Analyse() {
  const { toast, user } = useSession();
  const [id, setId] = useState<string | null>(null);
  useEffect(() => { setId(new URLSearchParams(window.location.search).get("job")); }, []);
  const begin = (j: string) => { setId(j); window.history.replaceState(null, "", `/analyse?job=${j}`); };
  const job = useQuery({ queryKey: ["analysis", id], queryFn: () => api(`/api/analyses/${id}`), enabled: !!id,
    refetchInterval: (q) => ((q.state.data as any)?.status === "running" ? 1000 : false) });
  const J: any = job.data;
  const run = useQuery({ queryKey: ["analysis-run", J?.run_id], queryFn: () => api(rq("/api/run", J.run_id)), enabled: J?.status === "done" && !!J?.run_id });
  const R: any = run.data;
  const qcl = useQueryClient();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { if (J?.status !== "running") return; const t = setInterval(() => setNow(Date.now()), 250); return () => clearInterval(t); }, [J?.status]);
  useEffect(() => { if (J?.status) qcl.invalidateQueries({ queryKey: keys.runs() }); }, [J?.status, qcl]); // the rail's deals list: Extracting, then the new deal
  const elapsed = J ? (J.status === "running" && J.t0_epoch ? Math.max(0, now / 1000 - J.t0_epoch) : J.seconds ?? Math.max(0, ...J.stages.map((s: any) => s.ended_s ?? 0))) : 0;
  const issuer = issuerName(R?.facts?.company_name?.value) || J?.file;
  const cancel = async () => { try { await api(`/api/analyses/${id}/cancel`, { method: "POST" }); toast("Cancelling at the next stage"); } catch (e: any) { toast(e.message); } };
  const nf = R ? (Object.values(R.facts) as any[]).filter((f) => f.value == null) : [];
  const publicDoc = !!R?.documents?.some((d: any) => d.doc_type === "rhp" && d.confidentiality === "Public");
  const cov = J?.coverage;
  const live = J?.live;
  const counters = cov ? [["Verified", cov.found - cov.to_review], ["Needs review", cov.to_review], ["Not found", cov.not_found], ["Remaining", 0]]
    : [["Verified", live?.verified ?? 0], ["Needs review", live?.needs_review ?? 0], ["Not found", "—"], ["Remaining", "—"]];
  return (
    <Frame>
      <div className="page">
        <PageHead title={J ? <>New appraisal · {issuer}</> : "New appraisal"}
          purpose={J ? `${J.file} · ${J.pages} pages · ${J.board === "sme" ? "SME" : "Mainboard"} · as-of ${J.as_of}${J.run_id ? ` · run ${J.run_id}` : ""} · existing appraisals are untouched.`
            : "Upload one RHP. TATHYA registers it, parses and locates the sections, extracts and verifies every field against its page, calculates, runs the policy checks and drafts the outputs."}>
          {J?.status === "running" && <button className="btn" onClick={cancel} disabled={!!J.cancel || user!.role === "approver" || user!.role === "auditor"} data-testid="cancel">{J.cancel ? "Cancelling…" : "Cancel run"}</button>}
          {J?.status === "done" && <Link className="btn primary" href={`/run/${J.run_id}`} data-testid="open-run">Open the appraisal</Link>}
          {J && J.status !== "running" && <button className="btn" onClick={() => { setId(null); window.history.replaceState(null, "", "/analyse"); }}>Another RHP</button>}
        </PageHead>
        {!id && <Upload onStarted={begin} />}
        {id && job.error && <div className="banner fail"><span>{(job.error as Error).message}</span></div>}
        {J?.status === "failed" && <div className="banner fail" role="alert"><span><b>The appraisal stopped.</b> {J.error}. Nothing was saved as a run.</span></div>}
        {J?.status === "cancelled" && <div className="banner warn" role="status"><span>{J.error}.</span></div>}
        {J?.draft_error && <div className="banner warn"><span>{J.draft_error}.</span></div>}
        {J && (
          <div className="grid" style={{ gridTemplateColumns: "minmax(0, 0.9fr) minmax(0, 1.25fr)", alignItems: "start" }}>
            <section className="card" aria-labelledby="pl-h">
              <div className="card-h"><h2 id="pl-h">Pipeline</h2><span className="sub num">{secs(elapsed)}{J.status === "running" ? " so far" : " in total"}{J.parse_cached ? " · pages parsed before (cache), not a cold start" : ""}</span></div>
              <table aria-live="polite" data-testid="pipeline"><tbody>
                {J.stages.map((s: any) => {
                  const st = J.status === "done" || s.ended_s != null ? "DONE" : s.started_s != null ? (J.status === "running" ? "RUNNING" : "FAILED") : "QUEUED";
                  const det: string[] = J.details?.[s.stage] || [];
                  return (
                    <tr key={s.stage} className={st === "RUNNING" ? "sel" : undefined} data-stage={s.stage} data-state={st}>
                      <td style={{ width: 110 }}><Progress p={st as any} /></td>
                      <td><b>{LABEL[s.stage] || s.stage}</b>
                        {s.stage === "register" && s.started_s != null && <div className="xs muted">{J.pages} pages · SHA-256 {String(J.sha256).slice(0, 8)}…</div>}
                        {["parse", "locate", "extract", "verify"].includes(s.stage) && det.length > 0 && <div className="xs muted">{det.length} document{det.length > 1 ? "s" : ""}</div>}
                        {s.stage === "verify" && live && <div className="xs muted">{live.verified + live.needs_review} values checked against their page</div>}
                        {s.stage === "draft" && J.status === "done" && !J.draft_error && <div className="xs muted">IC note, IPO Working, exception report and audit trail at v1</div>}</td>
                      <td className="r num small">{s.started_s != null ? secs((s.ended_s ?? elapsed) - s.started_s) : ""}</td>
                    </tr>
                  );
                })}
              </tbody></table>
            </section>
            <section className="card" aria-labelledby="cv-h">
              <div className="card-h"><h2 id="cv-h">Coverage so far</h2><span className="sub">values appear as they are verified against their page</span></div>
              <div className="card-b" style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 12 }} data-testid="coverage">
                {counters.map(([k, v]) => <div key={k as string}><div className="k">{k}</div><div className="bigval num" style={{ color: k === "Needs review" ? "var(--rev)" : k === "Remaining" || k === "Not found" ? "var(--muted)" : undefined }}>{v}</div></div>)}
              </div>
              {!cov && <p className="xs muted" style={{ padding: "0 16px 8px" }}>NOT FOUND is known only once every document is read; nothing is estimated.</p>}
              <table data-testid="live-rows">
                <thead><tr><th>Field</th><th className="r">Value</th><th>Source</th><th>Status</th><th /></tr></thead>
                <tbody>
                  {R ? nf.slice(0, 8).map((f) => (
                    <tr key={f.field_id}><td>{f.field_name}</td><td className="r">—</td><td>—</td><td><Status s="NOT FOUND" /></td><td className="r"><FindButton runId={J.run_id} f={f} publicDoc={publicDoc} /></td></tr>
                  )) : null}
                  {R && nf.length > 8 && <tr><td colSpan={5} className="small muted">and {nf.length - 8} more NOT FOUND: <Link href={`/run/${J.run_id}/evidence?filter=nf`}>open them in Evidence</Link></td></tr>}
                  {(live?.rows || []).slice(0, R ? 6 : 12).map((r: any) => (
                    <tr key={r.field_id}><td>{r.field_name}</td><td className="r num" style={{ maxWidth: 260, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={r.value}>{fmtFact(r.value, r.unit, "crore")}</td><td className="src">p.{r.page}</td>
                      <td><Status s={r.status === "verified" ? "VERIFIED" : "MANUAL REVIEW"} /></td><td /></tr>
                  ))}
                  {!live?.rows?.length && !R && <tr><td colSpan={5}><Empty title="No values yet.">They appear here as each document is verified.</Empty></td></tr>}
                </tbody>
              </table>
              <div className="card-f xs muted">&ldquo;Search with model&rdquo; sends only the public RHP pages for that field. Anything it returns goes to review with its quote; it is never auto-verified.</div>
            </section>
          </div>
        )}
      </div>
    </Frame>
  );
}
