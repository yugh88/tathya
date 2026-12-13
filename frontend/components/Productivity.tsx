// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { ErrorState, Loading } from "@/components/ui";
import { api, session } from "@/lib/api";

const fmt = (s: number) => (s >= 3600 ? `${(s / 3600).toFixed(2)} h` : s >= 60 ? `${Math.floor(s / 60)} min ${Math.round(s % 60)} s` : `${s.toFixed(1)} s`);

/** Time to first draft, manual vs TATHYA: the team time study where timed, the stated assumption where not.
 *  The Overview's "time saved" tile and this table use this one function, so they always agree. */
export function timeSaved(ev: any, tm: any) {
  const p = ev.productivity;
  const bd: Record<string, number> = p.baseline_breakdown;
  const locateAssumed = bd["read RHP & locate fields"];
  const m = tm.manual && !tm.manual.excluded ? tm.manual : null, r = tm.review?.approved && tm.review.full_review_hours ? tm.review : null;
  const locate = m ? m.extrapolated_hours : locateAssumed;
  const sg: Record<string, any> = tm.stages || {};
  const hoursOf = (k: string) => (k === "read RHP & locate fields" ? locate : sg[k] ? sg[k].extrapolated_hours : bd[k]);
  const manual = Object.keys(bd).reduce((a, k) => a + hoursOf(k), 0);
  const review = r ? r.full_review_hours : p.reviewer_hours_ASSUMPTION;
  const tathya = p.machine_hours_measured + review;
  return { p, bd, m, r, sg, hoursOf, manual, review, tathya, reduction: 1 - tathya / manual, measured: !!(m || r || Object.keys(sg).length) };
}

export default function Productivity() {
  const [ev, setEv] = useState<any>(null);
  const [tm, setTm] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const loadTiming = useCallback(() => api("/api/metrics/timing").then(setTm).catch(() => setTm({})), []);
  useEffect(() => { api("/api/metrics/eval").then(setEv).catch((e) => setErr(e.message)); loadTiming(); }, [loadTiming]);
  if (err) return <ErrorState msg={err} />;
  if (!ev?.productivity || !tm) return <Loading />;
  const t = ev.timing;
  const { p, bd, m, r, sg, hoursOf, manual, tathya, reduction, measured } = timeSaved(ev, tm);
  return (
    <div className="stack">
      <div className="grid g3">
        <div className="card stat tile"><span className="muted small">Time-to-first-draft reduction</span><b>{Math.round(reduction * 100)}%</b><span className="small">target ≥60% · {measured ? "uses the team time study" : "assumed baseline"}</span></div>
        <div className="card stat tile"><span className="muted small">Machine time (measured)</span><b>{(p.machine_hours_measured * 3600).toFixed(1)} s</b><span className="small">{t.rhp_pages}-page RHP parse {t.rhp_cold_parse_seconds}s + pipeline {t.pipeline_warm_seconds}s</span></div>
        <div className="card stat tile"><span className="muted small">Analyst hours freed / IPO</span><b>{(manual - tathya).toFixed(1)} h</b><span className="small">{measured ? "partly measured – see the table" : "assumption – validate with DCM"}</span></div>
      </div>
      <div className="card stack">
        <h2>First draft: manual vs TATHYA</h2>
        <table>
          <thead><tr><th>Stage</th><th className="num">Manual</th><th>Basis</th><th className="num">With TATHYA</th><th>Basis</th></tr></thead>
          <tbody>
            {Object.entries(bd).map(([k, v], i) => (
              <tr key={k}>
                <td>{k}</td>
                <td className="num">{hoursOf(k).toFixed(2)} h</td>
                <td className="small">{k === "read RHP & locate fields" && m ? <span className="chip pass">Timed: {m.seconds_per_field} s/field × {m.n_fields_total}</span>
                  : sg[k] ? <span className="chip pass">Timed: {sg[k].seconds_per_item} s/item × {sg[k].total_items}</span> : <span className="chip">Assumed</span>}</td>
                {i === 0 && <td className="num" rowSpan={Object.keys(bd).length}>{(p.machine_hours_measured * 3600).toFixed(1)} s</td>}
                {i === 0 && <td className="small" rowSpan={Object.keys(bd).length}><span className="chip pass">Measured</span></td>}
              </tr>
            ))}
            <tr><td>Reviewer checks, corrects, approves</td><td className="num">in the above</td><td /><td className="num">{r ? `${r.full_review_hours.toFixed(2)} h` : `${p.reviewer_hours_ASSUMPTION.toFixed(2)} h`}</td>
              <td className="small">{r ? <span className="chip pass">Timed: {r.seconds_per_field} s/field × {r.n_facts}</span> : <span className="chip">Assumed</span>}</td></tr>
            <tr className="total"><td>Total</td><td className="num">{manual.toFixed(2)} h</td><td /><td className="num">{tathya.toFixed(2)} h</td><td className="small">{Math.round(reduction * 100)}% less</td></tr>
          </tbody>
        </table>
        <p className="small muted">Timed by the project team on Tonbo, not by AU&apos;s DCM analysts; the PoC repeats the study with them. Untimed stages keep their assumed hours.</p>
      </div>
      {tm.manual?.excluded && <div className="card small" role="note"><b>Last field-finding test not used:</b> {tm.manual.excluded}</div>}
      <ManualTest fields={tm.manual_fields || []} result={tm.manual} onDone={loadTiming} />
      <ReviewTimer review={tm.review} cap={tm.idle_cap_seconds} onChange={loadTiming} />
      {tm.stages_excluded && <div className="card small" role="note"><b>Stage samples not used:</b> {tm.stages_excluded}</div>}
      <StageStudy tasks={tm.stage_tasks || []} results={sg} onDone={loadTiming} />
    </div>
  );
}

function ManualTest({ fields, result, onDone }: { fields: { field_id: string; label: string }[]; result: any; onDone: () => void }) {
  const [i, setI] = useState(-1);
  const [rows, setRows] = useState<{ field_id: string; seconds: number; answer: string }[]>([]);
  const [ans, setAns] = useState("");
  const [now, setNow] = useState(0);
  const [msg, setMsg] = useState<string | null>(null);
  const t0 = useRef(0);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (i < 0 || i >= fields.length) return;
    const h = setInterval(() => setNow(Date.now()), 200);
    return () => clearInterval(h);
  }, [i, fields.length]);
  const start = () => { setRows([]); setAns(""); setMsg(null); t0.current = Date.now(); setNow(Date.now()); setI(0); setTimeout(() => input.current?.focus(), 50); };
  const found = async () => {
    const row = { field_id: fields[i].field_id, seconds: Math.max(0.1, (Date.now() - t0.current) / 1000), answer: ans.trim() };
    const next = [...rows, row];
    setRows(next); setAns("");
    if (i + 1 < fields.length) { t0.current = Date.now(); setI(i + 1); input.current?.focus(); return; }
    setI(fields.length);
    try { await api("/api/timing", { method: "POST", json: { subject: "manual_test", payload: { fields: next } } }); setMsg("Saved to the review log."); onDone(); }
    catch (e: any) { setMsg(`Not saved: ${e.message}`); }
  };
  const running = i >= 0 && i < fields.length;
  return (
    <div className="card stack">
      <h2>Time study 1 · finding fields by hand</h2>
      <p className="small">Open the Tonbo RHP in <b>your own PDF viewer</b>, not in this app (<code>inputs/public/tonbo_RHP_2026-10-10_SEBI.pdf</code>).
        Press Start, find each field the way an analyst would, type the value and press Enter. Each field is timed separately; the average is scaled to all gold fields.</p>
      {running ? (
        <form className="stack" onSubmit={(e) => { e.preventDefault(); found(); }}>
          <div className="row"><span className="muted small">Field {i + 1} of {fields.length}</span><b className="right tabular">{((now - t0.current) / 1000).toFixed(1)} s</b></div>
          <label className="stack"><b>{fields[i].label}</b>
            <input ref={input} value={ans} onChange={(e) => setAns(e.target.value)} placeholder="Value as printed in the RHP" aria-label={fields[i].label} /></label>
          <div className="row"><button className="btn primary" type="submit">Found · next</button><button type="button" className="btn" onClick={() => setI(-1)}>Cancel</button></div>
        </form>
      ) : (
        <div className="row"><button className="btn primary" onClick={start}>{result ? "Run the test again" : "Start the 10-field test"}</button>{msg && <span className="small" role="status">{msg}</span>}</div>
      )}
      {result && !running && (
        <table>
          <caption className="small muted" style={{ textAlign: "left" }}>Last test: {result.by}, {new Date(result.at).toLocaleString()} · {result.seconds_per_field} s per field → {result.extrapolated_hours} h for {result.n_fields_total} fields</caption>
          <thead><tr><th>Field</th><th>Typed by hand</th><th>TATHYA (cited)</th><th className="num">Seconds</th></tr></thead>
          <tbody>{result.rows.map((x: any) => (
            <tr key={x.field_id}><td>{fields.find((f) => f.field_id === x.field_id)?.label || x.field_id}</td><td>{x.answer || "–"}</td><td>{x.engine_value ?? "NOT FOUND"}</td><td className="num">{x.seconds}</td></tr>
          ))}</tbody>
        </table>
      )}
    </div>
  );
}

function ReviewTimer({ review, cap, onChange }: { review: any; cap: number; onChange: () => void }) {
  const [msg, setMsg] = useState<string | null>(null);
  const role = typeof window !== "undefined" ? session()?.role : undefined;
  useEffect(() => {
    if (!review || review.approved) return;
    const h = setInterval(onChange, 15000);
    return () => clearInterval(h);
  }, [review, onChange]);
  const start = async () => {
    try { await api("/api/timing", { method: "POST", json: { subject: "review_start", payload: {} } }); setMsg("Timer started. Review the run; it stops when an approver approves."); onChange(); }
    catch (e: any) { setMsg(`Could not start: ${e.message}`); }
  };
  return (
    <div className="card stack">
      <h2>Time study 2 · timed review in TATHYA</h2>
      <p className="small">Start the timer, then review the run as you would before signing off: check the flagged exceptions and conflicts, spot-check fields against their pages,
        and have the reviewer mark the IC-note sections. The timer stops at the approver&apos;s approval. Active time counts each gap between actions up to {Math.round(cap / 60)} minutes, so breaks are not counted.</p>
      <div className="row">
        <button className="btn primary" onClick={start} disabled={role === "auditor"}>{review ? "Start a new timed review" : "Start timed review"}</button>
        {msg && <span className="small" role="status">{msg}</span>}
      </div>
      {review && (
        <table><tbody>
          <tr><td>Status</td><td>{review.approved ? <span className="chip pass">Stopped at approval by {review.approved_by}</span> : <span className="chip">Running (refreshes every 15 s)</span>}</td></tr>
          <tr><td>Started</td><td>{review.started_by}, {new Date(review.started_at).toLocaleString()}</td></tr>
          <tr><td>Active review time</td><td className="tabular"><b>{fmt(review.active_seconds)}</b> <span className="muted small">(wall clock {fmt(review.wall_seconds)})</span></td></tr>
          <tr><td>Scaled to a full review</td><td>{review.seconds_per_field ? `${review.seconds_per_field} s per field × ${review.n_facts} facts = ${review.full_review_hours} h` : "–"}</td></tr>
          <tr><td>Work done</td><td>{review.actions} actions · {review.fields_touched} field{review.fields_touched === 1 ? "" : "s"} accepted or corrected · {review.sections_marked} sections marked · {review.users.join(", ")}</td></tr>
        </tbody></table>
      )}
    </div>
  );
}

function StageStudy({ tasks, results, onDone }: { tasks: { stage: string; unit: string; task: string; total: number }[]; results: Record<string, any>; onDone: () => void }) {
  const [running, setRunning] = useState<string | null>(null);
  const [t0, setT0] = useState(0);
  const [now, setNow] = useState(0);
  const [done, setDone] = useState<Record<string, { seconds: number; items: string }>>({});
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => {
    if (!running) return;
    const h = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(h);
  }, [running]);
  const start = (k: string) => { setMsg(null); setRunning(k); setT0(Date.now()); setNow(Date.now()); };
  const stop = (k: string) => { setDone({ ...done, [k]: { seconds: (Date.now() - t0) / 1000, items: done[k]?.items || "" } }); setRunning(null); };
  const save = async (k: string) => {
    const d = done[k], items = parseInt(d.items, 10);
    if (!items || items < 1) { setMsg("Enter how many items you completed."); return; }
    try { await api("/api/timing", { method: "POST", json: { subject: "stage_sample", payload: { stage: k, items, seconds: Math.round(d.seconds) } } }); setMsg(`Saved: ${k}.`); onDone(); }
    catch (e: any) { setMsg(`Not saved: ${e.message}`); }
  };
  return (
    <div className="card stack">
      <h2>Time study 3 · the other manual stages, on a sample</h2>
      <p className="small">Do each task by hand, outside TATHYA (Excel, the RHP PDF, a blank document), the way an analyst would. Press Start, do the work, press Stop,
        enter how many items you actually completed, then Save. The time per item is scaled to the stage&apos;s full size on this IPO. One timer runs at a time.</p>
      <table>
        <thead><tr><th>Stage</th><th>Sample task</th><th>Timer</th><th>Items done</th><th>Result</th></tr></thead>
        <tbody>{tasks.map((t) => {
          const d = done[t.stage], r = results[t.stage], on = running === t.stage;
          return (
            <tr key={t.stage}>
              <td><b>{t.stage}</b><div className="small muted">{t.total} {t.unit}s in this IPO</div></td>
              <td className="small">{t.task}</td>
              <td className="nowrap">
                {on ? <><b className="tabular">{fmt((now - t0) / 1000)}</b> <button className="btn primary" onClick={() => stop(t.stage)}>Stop</button></>
                  : <button className="btn" disabled={!!running} onClick={() => start(t.stage)}>{d || r ? "Restart" : "Start"}</button>}
                {d && !on && <div className="small tabular">{fmt(d.seconds)}</div>}
              </td>
              <td>{d && !on ? <div className="row"><input style={{ width: 70 }} inputMode="numeric" aria-label={`${t.unit}s completed`} value={d.items}
                onChange={(e) => setDone({ ...done, [t.stage]: { ...d, items: e.target.value.replace(/[^0-9]/g, "") } })} />
                <button className="btn primary" onClick={() => save(t.stage)}>Save</button></div> : <span className="muted small">after Stop</span>}</td>
              <td className="small">{r ? <>{r.items} in {fmt(r.seconds)} → <b>{r.seconds_per_item} s/{t.unit}</b> × {r.total_items} = <b>{r.extrapolated_hours} h</b></> : <span className="muted">not timed</span>}</td>
            </tr>
          );
        })}</tbody>
      </table>
      {msg && <p className="small" role="status">{msg}</p>}
    </div>
  );
}
