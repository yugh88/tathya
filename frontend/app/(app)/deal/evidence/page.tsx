"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRun } from "@/components/RunContext";
import { ErrorState, Loading } from "@/components/Shell";
import { api, blobUrl } from "@/lib/api";
import { fmtFact, periodLabel, STATUS_TONE } from "@/lib/format";

const GROUP_ORDER = ["issuer", "issue", "capital", "allocation", "dates", "financials", "balance_sheet", "valuation", "objects", "risk", "anchor", "anchor_table", "anchor_mf"];

export default function Evidence() {
  const { run, loading, error, refresh, unit, toast, user } = useRun();
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("all");
  const [sel, setSel] = useState<string | null>(null);
  const [img, setImg] = useState<string | null>(null);
  const [dims, setDims] = useState<{ width: number; height: number } | null>(null);
  const [modal, setModal] = useState<null | "correct" | "na">(null);
  const [val, setVal] = useState("");
  const [reason, setReason] = useState("");
  const listRef = useRef<HTMLDivElement>(null);

  const facts = useMemo(() => {
    if (!run) return [] as any[];
    const all = Object.values(run.facts) as any[];
    return all
      .filter((f) => filter === "all" || (filter === "attention" ? ["needs_review", "not_found", "conflict", "rejected"].includes(f.validation_status) : f.criticality === "critical"))
      .filter((f) => !q || (f.field_name + " " + f.field_id).toLowerCase().includes(q.toLowerCase()))
      .sort((a, b) => (GROUP_ORDER.indexOf(a.group) - GROUP_ORDER.indexOf(b.group)) || a.field_id.localeCompare(b.field_id));
  }, [run, q, filter]);
  const cur = facts.find((f) => f.field_id === sel) || facts[0];

  useEffect(() => {
    if (sel || !facts[0]) return;
    const want = new URLSearchParams(window.location.search).get("f");
    setSel(want && facts.some((f) => f.field_id === want) ? want : facts[0].field_id);
    if (want) setTimeout(() => document.getElementById("f-" + want)?.scrollIntoView({ block: "center" }), 50);
  }, [facts, sel]);
  useEffect(() => {
    let url: string | null = null;
    setImg(null); setDims(null);
    const s = cur?.source;
    if (!s?.doc_id || !s?.page) return;
    Promise.all([blobUrl(`/api/docs/${s.doc_id}/pages/${s.page}.png?zoom=1.5`), api(`/api/docs/${s.doc_id}/pages/${s.page}`)])
      .then(([u, m]) => { url = u; setImg(u); setDims(m); }).catch(() => setImg(null));
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [cur?.source?.doc_id, cur?.source?.page]); // eslint-disable-line react-hooks/exhaustive-deps

  const move = useCallback((d: number) => {
    const i = facts.findIndex((f) => f.field_id === cur?.field_id);
    const n = facts[Math.max(0, Math.min(facts.length - 1, i + d))];
    if (n) { setSel(n.field_id); document.getElementById("f-" + n.field_id)?.scrollIntoView({ block: "nearest" }); }
  }, [facts, cur]);
  const accept = useCallback(async () => {
    if (!cur) return;
    try { await api(`/api/facts/${cur.field_id}/accept`, { method: "POST" }); toast(`Accepted ${cur.field_name}`); await refresh(); move(1); }
    catch (e: any) { toast(e.message); }
  }, [cur, refresh, toast, move]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (modal || (e.target as HTMLElement)?.closest("input,textarea,select") || e.altKey || e.metaKey || e.ctrlKey) return;
      if (e.key === "j") { e.preventDefault(); move(1); }
      if (e.key === "k") { e.preventDefault(); move(-1); }
      if (e.key === "a") { e.preventDefault(); accept(); }
      if (e.key === "c" && cur) { e.preventDefault(); setVal(String(cur.value ?? "")); setReason(""); setModal("correct"); }
      if (e.key === "n" && cur) { e.preventDefault(); setReason(""); setModal("na"); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [move, accept, cur, modal]);

  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const readOnly = user?.role === "auditor" || user?.role === "approver";

  const submit = async () => {
    try {
      if (modal === "correct") await api(`/api/facts/${cur.field_id}/correct`, { method: "POST", json: { value: val, reason } });
      else await api(`/api/facts/${cur.field_id}/na`, { method: "POST", json: { reason } });
      toast(modal === "correct" ? "Correction saved as a new version; original kept" : "Marked N.A. with reason");
      setModal(null); await refresh();
    } catch (e: any) { toast(e.message); }
  };

  const s = cur?.source;
  const bb = s?.bbox && dims ? s.bbox : null;
  let lastGroup = "";
  return (
    <div className="ev">
      <section className="card list" ref={listRef} aria-label="Extracted fields">
        <div className="row wrap" style={{ marginBottom: 6 }}>
          <input placeholder="Search fields…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search fields" className="grow" />
          <select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter">
            <option value="all">All ({Object.keys(run.facts).length})</option><option value="critical">Critical</option><option value="attention">Needs attention</option>
          </select>
        </div>
        <p className="small muted"><kbd>J</kbd>/<kbd>K</kbd> move · <kbd>A</kbd> accept · <kbd>C</kbd> correct · <kbd>N</kbd> N.A.</p>
        <div role="listbox" aria-label="Fields" aria-activedescendant={cur ? "f-" + cur.field_id : undefined} tabIndex={0}>
          {facts.map((f) => {
            const head = f.group !== lastGroup ? (lastGroup = f.group) : null;
            return (
              <div key={f.field_id}>
                {head && <div className="group-h">{head.replace(/_/g, " ")}</div>}
                <div id={"f-" + f.field_id} role="option" aria-selected={cur?.field_id === f.field_id}
                  className={"field" + (cur?.field_id === f.field_id ? " sel" : "")} onClick={() => setSel(f.field_id)}>
                  <div>
                    <div>{f.field_name} {f.period && <span className="muted small">· {periodLabel(f.period)}</span>}</div>
                    <div className="small muted">
                      <span className={`chip ${STATUS_TONE[f.review ? "corrected" : f.validation_status] || "muted"}`}>{f.review?.kind === "accept" ? "accepted" : f.review ? f.review.kind : f.validation_status}</span>{" "}
                      {f.criticality === "critical" && <span className="chip fail">critical</span>}{" "}
                      <span className="conf" title={`confidence ${f.confidence}`}><i style={{ width: `${Math.round(f.confidence * 100)}%` }} /></span>
                    </div>
                  </div>
                  <div className="v small">{fmtFact(f.value, f.unit, unit).slice(0, 40)}</div>
                </div>
              </div>
            );
          })}
        </div>
      </section>
      <section className="card viewer" aria-label="Source page">
        {cur && (
          <div className="stack">
            <div className="row wrap">
              <h2 style={{ margin: 0 }}>{cur.field_name}</h2>
              <span className={`chip ${STATUS_TONE[cur.validation_status] || "muted"}`}>{cur.validation_status}</span>
              {cur.extractor?.startsWith("llm") && <span className="chip ai">AI-extracted</span>}
              <div className="right row">
                <button className="primary" onClick={accept} disabled={readOnly}>Accept <kbd>A</kbd></button>
                <button onClick={() => { setVal(String(cur.value ?? "")); setReason(""); setModal("correct"); }} disabled={readOnly}>Correct <kbd>C</kbd></button>
                <button onClick={() => { setReason(""); setModal("na"); }} disabled={readOnly}>N.A. <kbd>N</kbd></button>
              </div>
            </div>
            <div className="grid g3">
              <div><div className="small muted">Value</div><b className="tabular">{fmtFact(cur.value, cur.unit, unit)}</b>{cur.review?.kind === "correct" && <div className="small muted">original {fmtFact(cur.original_value, cur.unit, unit)}</div>}</div>
              <div><div className="small muted">Source</div>{s ? <span>{s.file} · PDF p.{s.page}{s.printed_page ? ` (printed ${s.printed_page})` : ""}</span> : <span style={{ color: "var(--fail)" }}>NOT FOUND – not estimated</span>}</div>
              <div><div className="small muted">Confidence · extractor · agreement</div>{cur.confidence?.toFixed(2)} · {cur.extractor} · {cur.agreement}</div>
            </div>
            {s?.snippet && <div className="quote" aria-label="Verbatim quote">{s.snippet}</div>}
            {cur.note && <p className="small muted">{cur.note}</p>}
            {cur.review?.reason && <p className="small">Reviewer: <b>{cur.review.by}</b> – {cur.review.reason} (v{cur.review.version})</p>}
            {s?.page ? (
              img && dims ? (
                <div className="pagebox">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={img} alt={`${s.file} page ${s.page}`} />
                  {bb && <div className="hl" style={{ left: `${(bb[0] / dims.width) * 100}%`, top: `${(bb[1] / dims.height) * 100}%`, width: `${((bb[2] - bb[0]) / dims.width) * 100}%`, height: `${((bb[3] - bb[1]) / dims.height) * 100}%` }} />}
                </div>
              ) : <div className="skeleton" style={{ height: 500 }} aria-label="Loading page" />
            ) : null}
          </div>
        )}
      </section>
      {modal && (
        <div className="modal-back" role="dialog" aria-modal="true" aria-labelledby="mt" onKeyDown={(e) => e.key === "Escape" && setModal(null)}>
          <div className="card modal stack">
            <h2 id="mt">{modal === "correct" ? "Correct value" : "Mark not applicable"} – {cur.field_name}</h2>
            <p className="small muted">The original extracted value stays in the record; your change is saved as a new version in the audit chain.</p>
            {modal === "correct" && <label>New value {cur.unit && <span className="muted small">(unit {cur.unit}; enter the full number in base units)</span>}<br /><input autoFocus value={val} onChange={(e) => setVal(e.target.value)} style={{ width: "100%" }} /></label>}
            <label>Reason (required)<br /><textarea autoFocus={modal === "na"} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
            <div className="row"><button className="primary" onClick={submit} disabled={reason.trim().length < 5}>Save</button><button onClick={() => setModal(null)}>Cancel</button></div>
          </div>
        </div>
      )}
    </div>
  );
}
