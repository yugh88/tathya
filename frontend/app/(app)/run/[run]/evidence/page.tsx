"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Modal } from "@/components/Modal";
import { useRun } from "@/components/RunContext";
import { useSession } from "@/components/Session";
import { Card, Details, ErrorState, Loading, PageHead, ShowMore, StatusChip } from "@/components/ui";
import { api, blobUrl, markSeen, rq } from "@/lib/api";
import { fmtFact, periodLabel } from "@/lib/format";
import { fieldStatus, isCorrected, needsReview } from "@/lib/status";

type Filter = "all" | "review" | "nf" | "corrected";
const FILTERS: [Filter, string][] = [["all", "All"], ["review", "Needs review"], ["nf", "NOT FOUND"], ["corrected", "Corrected"]];
const CONFLICT_TYPES = ["conflicting_values", "stale_market_data", "low_confidence"];
const norm = (s: any) => String(s ?? "").replace(/\s+/g, " ").trim().toLowerCase();

function match(f: any, filter: Filter) {
  if (filter === "review") return needsReview(f);
  if (filter === "nf") return f.value === null || f.value === undefined;
  if (filter === "corrected") return isCorrected(f);
  return true;
}

function readUrl(): { f: string | null; filter: Filter } {
  const p = new URLSearchParams(window.location.search);
  const filter = (p.get("filter") as Filter) || "all";
  return { f: p.get("f"), filter: FILTERS.some(([k]) => k === filter) ? filter : "all" };
}

export default function Evidence() {
  const { run, loading, error } = useRun();
  const { unit } = useSession();
  const [filter, setFilterState] = useState<Filter>("all");
  const [sel, setSel] = useState<string | null>(null);
  const [q, setQ] = useState("");
  useEffect(() => {
    const sync = () => { const u = readUrl(); setFilterState(u.filter); setSel(u.f); };
    sync();
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, []);
  const push = (f: string | null, flt: Filter) => {
    const p = new URLSearchParams();
    if (flt !== "all") p.set("filter", flt);
    if (f) p.set("f", f);
    window.history.pushState(null, "", window.location.pathname + (p.toString() ? `?${p}` : ""));
    setSel(f); setFilterState(flt);
  };
  const facts = useMemo(() => (run ? (Object.values(run.facts) as any[]) : []), [run]);
  const shown = useMemo(() => facts.filter((f) => match(f, filter) && (!q || norm(f.field_name + " " + f.field_id).includes(norm(q))))
    .sort((a, b) => a.section_order - b.section_order || a.rhp_section.localeCompare(b.rhp_section) || a.field_id.localeCompare(b.field_id)), [facts, filter, q]);
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const cur = sel ? run.facts[sel] : null;
  if (cur) return <Split f={cur} list={shown.some((x) => x.field_id === cur.field_id) ? shown : facts} filter={filter} go={(id) => push(id, filter)} back={() => push(null, filter)} unit={unit} />;

  const counts = Object.fromEntries(FILTERS.map(([k]) => [k, facts.filter((f) => match(f, k)).length]));
  const groups: [string, any[]][] = [];
  for (const f of shown) {
    const g = groups.find(([n]) => n === f.rhp_section);
    if (g) g[1].push(f); else groups.push([f.rhp_section, [f]]);
  }
  return (
    <div className="stack">
      <PageHead title="Evidence & Extraction" purpose="Every field, grouped by the RHP section it comes from. Open a section, then a field to see its value beside the source page." />
      <Card title="Fields" purpose={`${facts.length} fields in this run, in RHP page order.`}
        actions={<input type="search" placeholder="Search fields…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search fields" />}>
        <div className="filters" role="group" aria-label="Filter fields">
          {FILTERS.map(([k, l]) => (
            <button key={k} className="fchip" aria-pressed={filter === k} onClick={() => push(null, k)}>{l} <span className="tabular">{counts[k]}</span></button>
          ))}
        </div>
        {groups.length === 0 && <p className="muted">No fields match.</p>}
        <div className="groups">
          {groups.map(([name, fs]) => {
            const nr = fs.filter(needsReview).length, nf = fs.filter((f) => f.value === null || f.value === undefined).length;
            return (
              <details key={name} className="group" open={filter !== "all" || !!q}>
                <summary>
                  <span className="g-name">{name}</span>
                  <span className="g-meta small muted tabular">{fs.length} field{fs.length > 1 ? "s" : ""}</span>
                  {nr > 0 && <span className="chip st manual mini">{nr} MANUAL REVIEW</span>}
                  {nf > 0 && <span className="chip st nf mini">{nf} NOT FOUND</span>}
                </summary>
                <ul className="fields">
                  <ShowMore items={fs} label="more fields" render={(f: any) => {
                    const st = fieldStatus(f, !!run.state.approval);
                    return (
                      <li key={f.field_id}>
                        <button className="frow" onClick={() => push(f.field_id, filter)} data-field={f.field_id}>
                          <span className="fname">{f.field_name}{f.period && <span className="muted small"> · {periodLabel(f.period)}</span>}</span>
                          <span className="fval tabular">{fmtFact(f.value, f.unit, unit).slice(0, 48)}</span>
                          <StatusChip s={st.s} tag={st.tag} />
                        </button>
                      </li>
                    );
                  }} />
                </ul>
              </details>
            );
          })}
        </div>
      </Card>
    </div>
  );
}

function Split({ f, list, filter, go, back, unit }: { f: any; list: any[]; filter: Filter; go: (id: string) => void; back: () => void; unit: any }) {
  const { run, runId, refresh, view } = useRun();
  const { user, toast } = useSession();
  const [img, setImg] = useState<string | null>(null);
  const [dims, setDims] = useState<{ width: number; height: number } | null>(null);
  const [modal, setModal] = useState<null | "correct" | "na">(null);
  const [val, setVal] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const top = useRef<HTMLDivElement>(null);
  const i = list.findIndex((x) => x.field_id === f.field_id);
  const s = f.source;
  const readOnly = !!view || user?.role === "auditor" || user?.role === "approver";
  const st = fieldStatus(f, !!run.state.approval);

  useEffect(() => {
    let url: string | null = null;
    setImg(null); setDims(null);
    if (!s?.doc_id || !s?.page) return;
    Promise.all([blobUrl(rq(`/api/docs/${s.doc_id}/pages/${s.page}.png?zoom=1.5`, runId)), api(rq(`/api/docs/${s.doc_id}/pages/${s.page}`, runId))])
      .then(([u, m]) => { url = u; setImg(u); setDims(m); }).catch(() => setImg(null));
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [s?.doc_id, s?.page, runId]);
  useEffect(() => { top.current?.scrollIntoView({ block: "start" }); markSeen(runId, "evidence"); }, [f.field_id, runId]);

  const move = useCallback((d: number) => { const n = list[Math.max(0, Math.min(list.length - 1, i + d))]; if (n && n.field_id !== f.field_id) go(n.field_id); }, [list, i, f.field_id, go]);
  const post = async (path: string, json?: any, msg?: string) => {
    setBusy(true);
    try { await api(rq(path, runId), { method: "POST", json }); if (msg) toast(msg); await refresh(); return true; }
    catch (e: any) { toast(e.message); return false; } finally { setBusy(false); }
  };
  const accept = useCallback(async () => { if (!readOnly && await post(`/api/facts/${f.field_id}/accept`, undefined, `Accepted ${f.field_name}`)) move(1); }, [f, readOnly, move]); // eslint-disable-line react-hooks/exhaustive-deps
  const openCorrect = (v?: string, why?: string) => { setVal(v ?? String(f.value ?? "")); setReason(why ?? ""); setModal("correct"); };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (modal || (e.target as HTMLElement)?.closest("input,textarea,select,summary") || e.altKey || e.metaKey || e.ctrlKey) return;
      if (e.key === "j") { e.preventDefault(); move(1); }
      if (e.key === "k") { e.preventDefault(); move(-1); }
      if (e.key === "Escape") { e.preventDefault(); back(); }
      if (readOnly) return;
      if (e.key === "a") { e.preventDefault(); accept(); }
      if (e.key === "c") { e.preventDefault(); openCorrect(); }
      if (e.key === "n") { e.preventDefault(); setReason(""); setModal("na"); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  const submit = async () => {
    const ok = modal === "correct"
      ? await post(`/api/facts/${f.field_id}/correct`, { value: val, reason }, "Correction saved: a new version; the original value is kept")
      : await post(`/api/facts/${f.field_id}/na`, { reason }, "Marked N.A. with reason: a new version");
    if (ok) setModal(null);
  };
  const find = async () => { await post(`/api/facts/${f.field_id}/find`, undefined, "Model answer queued for review: it changes nothing until a person applies it"); };
  const bb = s?.bbox && dims ? s.bbox : null;
  const quoteDiffers = s?.snippet && norm(s.snippet) !== norm(f.value) && !norm(s.snippet).startsWith(norm(f.value).slice(0, 200));
  const related = run.exceptions.filter((e: any) => String(e.subject).split(", ").includes(f.field_id));
  const publicRhp = run.documents.some((d: any) => d.doc_type === "rhp" && d.confidentiality === "Public");
  const nf = f.value === null || f.value === undefined;

  return (
    <div className="stack" ref={top}>
      <div className="split-nav">
        <button onClick={back}>← All fields{filter !== "all" ? ` (${FILTERS.find(([k]) => k === filter)?.[1]})` : ""}</button>
        <span className="muted small tabular">{i + 1} of {list.length} · {f.rhp_section}</span>
        <span className="right row">
          <button onClick={() => move(-1)} disabled={i <= 0} aria-label="Previous field">↑ <kbd>K</kbd></button>
          <button onClick={() => move(1)} disabled={i >= list.length - 1} aria-label="Next field">↓ <kbd>J</kbd></button>
        </span>
      </div>
      <div className="split">
        <section className="card split-value" aria-labelledby="fh">
          <header className="sc-head">
            <div className="sc-title"><h2 id="fh">{f.field_name}{f.period && <span className="muted"> · {periodLabel(f.period)}</span>}</h2>
              <p className="sc-purpose">{s ? <>{s.file} · PDF p.{s.page}{s.printed_page ? ` (printed ${s.printed_page})` : ""}</> : "No source: not located in the documents"}</p></div>
            <StatusChip s={st.s} tag={st.tag} />
          </header>
          <div className="value-block">
            <div className="small muted">Value</div>
            <div className={"value tabular" + (nf ? " nf" : "")} data-testid="field-value">{nf ? "NOT FOUND, not estimated" : fmtFact(f.value, f.unit, unit)}</div>
            {isCorrected(f) && <div className="small muted">Original: {fmtFact(f.original_value, f.unit, unit)} · {f.review.by}: {f.review.reason}</div>}
          </div>
          {quoteDiffers && <div className="quote" aria-label="Verbatim quote">{s.snippet}</div>}
          {f.suggestion && (
            <div className="suggestion" role="note">
              <div className="row wrap"><b>Model answer</b><StatusChip s={f.suggestion.status} /><span className="small muted">{f.suggestion.model} · asked by {f.suggestion.by}</span></div>
              {f.suggestion.value ? <>
                <div className="tabular"><b>{f.suggestion.value}</b> · p.{f.suggestion.page} · quote {f.suggestion.quote_verified ? "found on the page" : "NOT found on the page"}</div>
                {f.suggestion.quote && <div className="quote small">{f.suggestion.quote}</div>}
                <button onClick={() => openCorrect(f.suggestion.value, `Model answer checked against p.${f.suggestion.page} of ${f.suggestion.document}`)} disabled={readOnly}>Use this value (correction with reason)</button>
              </> : <p className="small">The model did not find it on the pages it was given ({(f.suggestion.pages_sent || []).join(", ") || "none"}).</p>}
            </div>
          )}
          <div className="row wrap actions">
            <button className="primary" onClick={accept} disabled={readOnly || busy || nf}>Accept <kbd>A</kbd></button>
            <button onClick={() => openCorrect()} disabled={readOnly || busy}>Correct <kbd>C</kbd></button>
            <button onClick={() => { setReason(""); setModal("na"); }} disabled={readOnly || busy}>N.A. <kbd>N</kbd></button>
            {nf && <button onClick={find} disabled={readOnly || busy || !f.model_findable || !publicRhp}
              title={!f.model_findable ? "The model path does not cover this field" : !publicRhp ? "Only Public documents can go to an external model" : "Sends the relevant public RHP pages; the answer is queued for review"}>Find with the model</button>}
          </div>
          {readOnly && <p className="small muted">{view ? "Viewing an earlier version: read-only." : `${user?.role} is read-only here.`}</p>}
          <Details summary="Details">
            <div className="grid g3 small">
              <div><div className="muted">Confidence</div>{f.confidence?.toFixed(2)}</div>
              <div><div className="muted">Extractor</div>{f.extractor}</div>
              <div><div className="muted">Agreement</div>{f.agreement || "–"}</div>
              {f.unit_check && <div><div className="muted">Unit check</div>{f.unit_check}</div>}
              {f.unit_declared && <div><div className="muted">Unit declared</div>{f.unit_declared}</div>}
            </div>
            {f.note && <p className="small muted">{f.note}</p>}
            <History fid={f.field_id} />
            {related.map((e: any) => <Exception key={e.exc_id} e={e} f={f} readOnly={!!view} />)}
          </Details>
        </section>
        <section className="card split-page" aria-label="Source page">
          {s?.page ? (img && dims ? (
            <div className="pagebox">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={img} alt={`${s.file} page ${s.page}`} />
              {bb && <div className="hl" data-testid="highlight" style={{ left: `${(bb[0] / dims.width) * 100}%`, top: `${(bb[1] / dims.height) * 100}%`, width: `${((bb[2] - bb[0]) / dims.width) * 100}%`, height: `${((bb[3] - bb[1]) / dims.height) * 100}%` }} />}
            </div>
          ) : <div className="skeleton" style={{ height: 520 }} aria-label="Loading page" />)
            : <p className="muted">No source page: this value was not located in the documents, and is never estimated.</p>}
        </section>
      </div>
      {modal && (
        <Modal onClose={() => setModal(null)} labelledBy="mt">
          <div className="stack">
            <h2 id="mt">{modal === "correct" ? "Correct value" : "Mark not applicable"}: {f.field_name}</h2>
            <p className="small muted">The original stays in the record. This creates version {run.state.current_version + 1}; dependent calculations, policy checks and outputs turn STALE until regenerated, and an approver who did not make the change approves it.</p>
            {modal === "correct" && <label>New value {f.unit && f.unit !== "text" && <span className="muted small">(unit {f.unit}; the full number in base units)</span>}<br /><input data-autofocus value={val} onChange={(e) => setVal(e.target.value)} style={{ width: "100%" }} /></label>}
            <label>Reason (required)<br /><textarea data-autofocus={modal === "na" ? "" : undefined} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
            <div className="row"><button className="primary" onClick={submit} disabled={reason.trim().length < 5 || busy}>Save</button><button onClick={() => setModal(null)}>Cancel</button></div>
          </div>
        </Modal>
      )}
    </div>
  );
}

function History({ fid }: { fid: string }) {
  const { runId, run } = useRun();
  const [h, setH] = useState<any[] | null>(null);
  useEffect(() => { api(rq(`/api/facts/${fid}/history`, runId)).then(setH).catch(() => setH([])); }, [fid, runId, run?.state?.current_version]);
  if (!h || h.length === 0) return <p className="small muted">No reviewer actions on this field.</p>;
  return (
    <table className="small">
      <thead><tr><th>Run version</th><th>Action</th><th>By</th><th>Value</th><th>Reason</th></tr></thead>
      <tbody>{h.map((a) => (
        <tr key={a.seq}><td className="tabular">{a.run_version ? `v${a.run_version}` : "–"}</td><td>{a.kind}</td><td>{a.user}</td>
          <td className="tabular">{a.kind === "suggest" ? `model: ${a.after?.value ?? "nothing"}` : a.after === null ? "" : String(a.after)}</td><td>{a.reason}</td></tr>
      ))}</tbody>
    </table>
  );
}

/** An exception on this field; a source conflict is resolved here, with a rationale. */
function Exception({ e, f, readOnly }: { e: any; f: any; readOnly: boolean }) {
  const { run, runId, refresh } = useRun();
  const { user, toast } = useSession();
  const [why, setWhy] = useState("");
  const conflict = CONFLICT_TYPES.includes(e.type);
  const rank = (file: string) => run.documents.find((d: any) => d.filename === file)?.hierarchy_rank ?? "–";
  const cands = e.candidates?.length ? e.candidates : f.source ? [{ value: f.value, file: f.source.file, page: f.source.page, extractor: f.extractor }] : [];
  const can = !readOnly && (user?.role === "reviewer" || user?.role === "approver") && e.status === "open";
  const choose = async (value: string) => {
    try { await api(rq(`/api/exceptions/${e.exc_id}/resolve`, runId), { method: "POST", json: { field_id: f.field_id, value, reason: why } }); toast("Resolved with rationale: a new version"); setWhy(""); await refresh(); }
    catch (x: any) { toast(x.message); }
  };
  return (
    <div className="exc" id={e.exc_id}>
      <div className="row wrap"><b className="small tabular">{e.exc_id}</b><span className="small">{e.type.replace(/_/g, " ")}</span>
        <StatusChip s={e.status === "open" ? "MANUAL REVIEW" : "PASS"} tag={e.status} /></div>
      <p className="small">{e.message}</p>
      {conflict && cands.length > 0 && (
        <>
          <table className="small">
            <thead><tr><th>Candidate</th><th>Source</th><th className="num">Hierarchy rank</th><th /></tr></thead>
            <tbody>{cands.map((c: any, k: number) => (
              <tr key={k}><td className="tabular"><b>{String(c.value)}</b></td><td>{c.file}{c.page ? ` p.${c.page}` : ""}</td><td className="num">{rank(c.file)}</td>
                <td><button onClick={() => choose(String(c.value))} disabled={!can || why.trim().length < 5}>Choose</button></td></tr>
            ))}</tbody>
          </table>
          {e.status === "open" && <label className="small">Rationale (required; reviewer or approver)<textarea value={why} onChange={(x) => setWhy(x.target.value)} disabled={!can} /></label>}
        </>
      )}
    </div>
  );
}
