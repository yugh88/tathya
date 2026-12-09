"use client";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Modal } from "@/components/Modal";
import { excTarget } from "@/components/nav";
import { useDraft, useRun } from "@/components/RunContext";
import { ErrorState, Loading } from "@/components/Shell";
import { api, blobUrl } from "@/lib/api";
import { fmtFact, periodLabel, STATUS_TONE } from "@/lib/format";

const GROUP_ORDER = ["issuer", "issue", "capital", "allocation", "dates", "financials", "balance_sheet", "valuation", "objects", "risk", "anchor", "anchor_table", "anchor_mf"];

export default function Evidence() {
  const { run, loading, error, refresh, unit, toast, user } = useRun();
  const [q, setQ] = useDraft("evidence.q", "");
  const [filter, setFilter] = useDraft("evidence.filter", "all");
  const [sel, setSel] = useDraft<string | null>("evidence.sel", null);
  const [img, setImg] = useState<string | null>(null);
  const [dims, setDims] = useState<{ width: number; height: number } | null>(null);
  const [modal, setModal] = useDraft<null | "correct" | "na">("evidence.modal", null);
  const [val, setVal] = useDraft("evidence.val", "");
  const [reason, setReason] = useDraft("evidence.reason", "");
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
  const reveal = (id: string, center = false) => setTimeout(() => {
    const list = listRef.current, el = document.getElementById("f-" + id);
    if (!list || !el) return;
    const top = el.getBoundingClientRect().top - list.getBoundingClientRect().top + list.scrollTop, bottom = top + el.offsetHeight;
    if (center) list.scrollTop = top - list.clientHeight / 2;
    else if (top < list.scrollTop + 40) list.scrollTop = top - 40;
    else if (bottom > list.scrollTop + list.clientHeight) list.scrollTop = bottom - list.clientHeight;
  }, 60);

  // a deep link (?f=field) always wins over the remembered selection
  useEffect(() => {
    if (!run) return;
    const want = new URLSearchParams(window.location.search).get("f");
    if (want && run.facts[want]) {
      if (!facts.some((f) => f.field_id === want)) { setFilter("all"); setQ(""); }
      setSel(want);
      reveal(want, true);
    } else if (!sel && facts[0]) setSel(facts[0].field_id);
    else if (sel) reveal(sel, true);
  }, [run]); // eslint-disable-line react-hooks/exhaustive-deps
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
    if (n) { setSel(n.field_id); reveal(n.field_id); }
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
      setModal(null); setVal(""); setReason(""); await refresh();
    } catch (e: any) { toast(e.message); }
  };

  const s = cur?.source;
  const bb = s?.bbox && dims ? s.bbox : null;
  const openExc = cur ? run.exceptions.filter((e: any) => e.subject === cur.field_id && e.status === "open") : [];
  let lastGroup = "";
  return (
    <div className="ev">
      <section className="card list" ref={listRef} aria-label="Extracted fields">
        <div className="row wrap" style={{ marginBottom: 8 }}>
          <input placeholder="Search fields…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search fields" className="grow" />
          <select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter">
            <option value="all">All ({Object.keys(run.facts).length})</option><option value="critical">Critical</option><option value="attention">Needs attention</option>
          </select>
        </div>
        <p className="small muted" style={{ marginBottom: 4 }}><kbd>J</kbd>/<kbd>K</kbd> move · <kbd>A</kbd> accept · <kbd>C</kbd> correct · <kbd>N</kbd> N.A.</p>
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
              {openExc.map((e: any) => <Link key={e.exc_id} href={excTarget(e, run) === `/deal/evidence?f=${encodeURIComponent(cur.field_id)}` ? `/deal/exceptions#${e.exc_id}` : excTarget(e, run)} className="chip cond">{e.exc_id} · {e.type.replace(/_/g, " ")}</Link>)}
              <div className="right row wrap">
                <button className="primary" onClick={accept} disabled={readOnly}>Accept <kbd>A</kbd></button>
                <button onClick={() => { setVal(String(cur.value ?? "")); setReason(""); setModal("correct"); }} disabled={readOnly}>Correct <kbd>C</kbd></button>
                <button onClick={() => { setReason(""); setModal("na"); }} disabled={readOnly}>N.A. <kbd>N</kbd></button>
              </div>
            </div>
            <div className="grid g3">
              <div><div className="small muted">Value</div><b className="tabular">{fmtFact(cur.value, cur.unit, unit)}</b>{cur.review?.kind === "correct" && <div className="small muted">original {fmtFact(cur.original_value, cur.unit, unit)}</div>}</div>
              <div><div className="small muted">Source</div>{s ? <span>{s.file} · PDF p.{s.page}{s.printed_page ? ` (printed ${s.printed_page})` : ""}</span> : <span className="chip fail">NOT FOUND, not estimated</span>}</div>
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
      {modal && cur && (
        <Modal onClose={() => setModal(null)} labelledBy="mt">
          <div className="stack">
            <h2 id="mt">{modal === "correct" ? "Correct value" : "Mark not applicable"} – {cur.field_name}</h2>
            <p className="small muted">The original extracted value stays in the record; your change is saved as a new version in the audit chain.</p>
            {modal === "correct" && <label>New value {cur.unit && <span className="muted small">(unit {cur.unit}; enter the full number in base units)</span>}<br /><input data-autofocus value={val} onChange={(e) => setVal(e.target.value)} style={{ width: "100%" }} /></label>}
            <label>Reason (required)<br /><textarea data-autofocus={modal === "na" ? "" : undefined} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
            <div className="row"><button className="primary" onClick={submit} disabled={reason.trim().length < 5}>Save</button><button onClick={() => setModal(null)}>Cancel</button></div>
          </div>
        </Modal>
      )}
    </div>
  );
}
