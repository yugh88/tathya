"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Frame } from "@/components/Frame";
import { useSession } from "@/components/Session";
import { Banner, Card, PageHead, ShowMore, StatusChip } from "@/components/ui";
import { api, rq } from "@/lib/api";

const STAGE_LABEL: Record<string, string> = {
  parse: "Parse pages (text layer, OCR where scanned)", locate: "Locate the SEBI sections",
  extract: "Extract fields", verify: "Verify every quote on its page", calculate: "Calculate (Decimal engine)",
  policy: "Run the policy checks",
};

function FindButton({ runId, f, publicDoc, onDone }: { runId: string; f: any; publicDoc: boolean; onDone: (a: any) => void }) {
  const { user, toast } = useSession();
  const [busy, setBusy] = useState(false);
  const can = (user?.role === "analyst" || user?.role === "reviewer") && publicDoc && f.model_findable;
  const why = !publicDoc ? "Only Public documents can go to an external model" : !f.model_findable ? "The model path does not cover this field" : "Analyst or reviewer only";
  const go = async () => {
    setBusy(true);
    try { const r = await api(rq(`/api/facts/${f.field_id}/find`, runId), { method: "POST" }); onDone(r.suggestion); toast("Model answer queued for review"); }
    catch (e: any) { toast(e.message); } finally { setBusy(false); }
  };
  return <button onClick={go} disabled={!can || busy} title={can ? "Sends this RHP's relevant public pages to the model; the answer goes to the review queue" : why}>{busy ? "Asking…" : "Find with the model"}</button>;
}

export default function Analyse() {
  const { user } = useSession();
  const [file, setFile] = useState<File | null>(null);
  const [board, setBoard] = useState("mainboard");
  const [asOf, setAsOf] = useState("");
  const [conf, setConf] = useState("Public");
  const [job, setJob] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [run, setRun] = useState<any>(null);
  const [answers, setAnswers] = useState<Record<string, any>>({});
  const can = user?.role === "analyst" || user?.role === "reviewer";

  useEffect(() => {
    if (!job || job.status !== "running") return;
    const t = setInterval(async () => {
      try { setJob(await api(`/api/analyses/${job.id}`)); } catch (e: any) { setErr(e.message); }
    }, 1000);
    return () => clearInterval(t);
  }, [job]);
  useEffect(() => { if (job?.status === "done" && job.run_id) api(rq("/api/run", job.run_id)).then(setRun).catch((e) => setErr(e.message)); }, [job?.status, job?.run_id]); // eslint-disable-line react-hooks/exhaustive-deps

  const start = async () => {
    if (!file) return;
    setErr(null); setRun(null); setAnswers({});
    const fd = new FormData(); fd.append("file", file); fd.append("board", board); fd.append("as_of", asOf); fd.append("confidentiality", conf);
    try { setJob(await api("/api/analyses", { method: "POST", body: fd })); } catch (e: any) { setErr(e.message); }
  };
  const idx = job ? job.stages.findIndex((s: any) => s.stage === job.stage) : -1;
  const nf = run ? (Object.values(run.facts) as any[]).filter((f) => f.value === null || f.value === undefined) : [];
  const publicDoc = !!run?.documents?.some((d: any) => d.doc_type === "rhp" && d.confidentiality === "Public");

  return (
    <Frame>
      <div className="stack">
        <PageHead title="Analyse a new RHP" purpose="Upload one RHP. TATHYA parses it, locates the sections, extracts and verifies the fields, calculates and runs the policy checks; the run opens as its own workspace." />
        {err && <Banner kind="blocked">{err}</Banner>}
        <Card title="1 · Upload" purpose="PDF only, up to 64 MB and 1,200 pages. The file is quarantined first (type, active content, encryption, page count)."
          actions={<button className="primary" onClick={start} disabled={!file || !can || job?.status === "running"}>Start analysis</button>}>
          <div className="grid g4 form">
            <label className="small">RHP (PDF)<input type="file" accept="application/pdf,.pdf" aria-label="RHP PDF" onChange={(e) => setFile(e.target.files?.[0] || null)} /></label>
            <label className="small">Board<select value={board} onChange={(e) => setBoard(e.target.value)}><option value="mainboard">Mainboard</option><option value="sme">SME</option></select></label>
            <label className="small">Appraisal as-of<input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} aria-label="As-of date" /></label>
            <label className="small">Confidentiality<select value={conf} onChange={(e) => setConf(e.target.value)}>{["Public", "Internal", "Confidential", "Restricted"].map((c) => <option key={c}>{c}</option>)}</select></label>
          </div>
          {!can && <p className="small muted">Analyst or reviewer role only.</p>}
          <p className="small muted">Only a Public RHP can ever be sent to an external model. Limits and the proposal are SYNTHETIC test values for an uploaded RHP.</p>
        </Card>

        {job && (
          <Card title="2 · Progress" purpose={`${job.file} · ${job.pages} pages · ${job.board === "sme" ? "SME" : "Mainboard"} · as-of ${job.as_of}`}>
            <ol className="stages-list" aria-live="polite">
              {job.stages.map((s: any, i: number) => {
                const state = job.status === "done" || (s.started_s !== null && i < idx) ? "done" : job.status === "running" && i === idx ? "running" : job.status === "failed" && i === idx ? "failed" : "pending";
                return (
                  <li key={s.stage} className={state} data-stage={s.stage}>
                    <span className="dot" aria-hidden /> <b>{s.stage}</b> <span className="muted">{STAGE_LABEL[s.stage]}</span>
                    <span className="right small tabular muted">{s.started_s !== null ? `started +${s.started_s.toFixed(1)} s` : ""}</span>
                    <span className="sr-only">{state}</span>
                  </li>
                );
              })}
            </ol>
            {job.status === "done" && <p className="small muted">Measured: {job.seconds} s end to end on this machine{job.parse_cached ? "; this RHP was parsed before, so its parsed pages came from the cache and this is not a cold-start time" : ""}.</p>}
            {job.status === "failed" && <Banner kind="blocked">{job.error}</Banner>}
          </Card>
        )}

        {job?.status === "done" && run && (
          <Card title="3 · Coverage" purpose="What was found, what a person must check, and what is not in the document."
            actions={<Link className="btn primary" href={`/run/${job.run_id}`}>Open the workspace</Link>}>
            <p className="coverage" data-testid="coverage">
              <b className="tabular">{job.coverage.found} of {job.coverage.fields}</b> found · <b className="tabular">{job.coverage.to_review}</b> to review · <b className="tabular">{job.coverage.not_found}</b> NOT FOUND
            </p>
            {nf.length > 0 && (
              <table className="nf-table">
                <thead><tr><th>NOT FOUND field</th><th>Status</th><th>Model</th></tr></thead>
                <tbody>
                  <ShowMore items={nf} cols={3} label="more NOT FOUND fields" render={(f: any) => (
                    <tr key={f.field_id} data-field={f.field_id}>
                      <td>{f.field_name}{f.period && <span className="muted small"> · {f.period}</span>}</td>
                      <td>{answers[f.field_id] ? <StatusChip s={answers[f.field_id].status} tag={answers[f.field_id].value ? `model: ${answers[f.field_id].value} (p.${answers[f.field_id].page})` : "model found nothing"} /> : <StatusChip s="NOT FOUND" />}</td>
                      <td>{answers[f.field_id] ? <Link href={`/run/${job.run_id}/evidence?f=${encodeURIComponent(f.field_id)}`}>Review →</Link>
                        : <FindButton runId={job.run_id} f={f} publicDoc={publicDoc} onDone={(a) => setAnswers((x) => ({ ...x, [f.field_id]: a }))} />}</td>
                    </tr>
                  )} />
                </tbody>
              </table>
            )}
          </Card>
        )}
      </div>
    </Frame>
  );
}
