// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { useQueryClient } from "@tanstack/react-query";
import { useVirtualizer } from "@tanstack/react-virtual";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { srcLabel } from "@/components/Facts";
import { Field, Modal } from "@/components/Modal";
import { PageView } from "@/components/PageView";
import { useRun } from "@/components/RunContext";
import { useSession } from "@/components/Session";
import { Status } from "@/components/Status";
import { Empty, ErrorState, Loading, PageHead } from "@/components/ui";
import { api, markSeen, rq } from "@/lib/api";
import { fmtFact, periodLabel, shortDate } from "@/lib/format";
import { prefetchPage } from "@/lib/pages";
import { fieldStatus, isCorrected, needsReview } from "@/lib/status";
import { summariseImpact, usedBy } from "@/lib/impact";
import { useAction, useExceptions } from "@/lib/store";

type Filter = "all" | "review" | "conflict" | "nf" | "corrected" | "critical";
const FILTERS: [Filter, string][] = [["all", "All"], ["review", "Needs review"], ["conflict", "Conflicts"], ["nf", "Not found"], ["corrected", "Corrected"], ["critical", "Critical only"]];

const nf = (f: any) => f.value === null || f.value === undefined;
function listValue(f: any, unit: any) {
  if (!["text", "date", null, undefined].includes(f.unit)) return fmtFact(f.value, f.unit, unit);
  const d = shortDate(String(f.value));
  return d !== String(f.value) ? d : String(f.value).length > 28 ? <span className="muted">text</span> : String(f.value);
}

export default function Evidence() {
  const { run, runId, view, error } = useRun();
  const { unit, setUnit } = useSession();
  const exc = useExceptions(runId, view);
  const qc = useQueryClient();
  const [filter, setFilter] = useState<Filter>("all");
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const fl = sp.get("filter") as Filter | null;
    if (fl && FILTERS.some(([k]) => k === fl)) setFilter(fl);
    if (sp.get("f")) setSel(sp.get("f"));
    markSeen(runId, "evidence");
  }, [runId]);
  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    if (sel) sp.set("f", sel); else sp.delete("f");
    if (filter !== "all") sp.set("filter", filter); else sp.delete("filter");
    window.history.replaceState(null, "", `${window.location.pathname}${sp.size ? `?${sp}` : ""}`);
  }, [sel, filter]);

  const conflicted = useMemo(() => new Set(((exc.data?.items || []) as any[])
    .filter((e) => e.kind === "conflict" && e.status === "open").flatMap((e) => String(e.subject).split(", "))), [exc.data]);
  const all = useMemo(() => (run ? (Object.values(run.facts) as any[]).slice().sort((a, b) => (a.section_order ?? 0) - (b.section_order ?? 0)) : []), [run]);
  const test = useCallback((f: any, k: Filter) => k === "all" ? true : k === "review" ? needsReview(f) || conflicted.has(f.field_id)
    : k === "conflict" ? conflicted.has(f.field_id) : k === "nf" ? nf(f) : k === "corrected" ? isCorrected(f) : f.criticality === "critical", [conflicted]);
  const needle = q.trim().toLowerCase();
  const list = useMemo(() => all.filter((f) => test(f, filter) && (!needle || `${f.field_name} ${f.field_id} ${f.rhp_section}`.toLowerCase().includes(needle))), [all, filter, needle, test]);
  const queue = useMemo(() => all.filter((f) => test(f, "review")), [all, test]);
  const rows = useMemo(() => {
    const out: ({ g: string } | { f: any })[] = [];
    let last: string | null = null;
    for (const f of list) { if (f.rhp_section !== last) { out.push({ g: f.rhp_section }); last = f.rhp_section; } out.push({ f }); }
    return out;
  }, [list]);
  const current = (sel && run?.facts[sel]) || list[0] || null;
  const scroller = useRef<HTMLDivElement>(null);
  const v = useVirtualizer({ count: rows.length, getScrollElement: () => scroller.current, estimateSize: (i) => ("g" in rows[i] ? 33 : 52), overscan: 12 });
  const idx = current ? list.findIndex((f) => f.field_id === current.field_id) : -1;
  const move = useCallback((d: number) => {
    const n = list[Math.max(0, Math.min(list.length - 1, idx + d))];
    if (!n) return;
    setSel(n.field_id);
    const ri = rows.findIndex((r) => "f" in r && r.f.field_id === n.field_id);
    if (ri >= 0) v.scrollToIndex(ri, { align: "auto" });
  }, [list, idx, rows, v]);
  const scrolled = useRef(false);
  useEffect(() => { // a deep link (?f=) opens with its row in view
    if (scrolled.current || !sel || !rows.length) return;
    const ri = rows.findIndex((r) => "f" in r && r.f.field_id === sel);
    if (ri >= 0) { v.scrollToIndex(ri, { align: "center" }); scrolled.current = true; }
  }, [sel, rows, v]);
  useEffect(() => { // warm the neighbours' pages so J/K feels instant
    if (!run || idx < 0) return;
    for (const d of [1, -1, 2]) prefetchPage(qc, runId, list[idx + d]?.source);
  }, [idx, list, qc, runId, run]);

  if (error) return <ErrorState msg={error} />;
  if (!run) return <Loading rows={10} />;
  const count = (k: Filter) => all.filter((f) => test(f, k)).length;
  return (
    <div className="page">
      <PageHead title="Evidence" purpose="Each value sits next to the page it came from. Nothing is shown without a source.">
        <input type="search" placeholder={`Search ${all.length} fields…`} value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search fields" style={{ width: 260 }} />
      </PageHead>
      <div className="row" style={{ flexWrap: "wrap" }}>
        <div className="row" role="group" aria-label="Filter fields" style={{ flexWrap: "wrap", gap: 6 }}>
          {FILTERS.map(([k, l]) => (
            <button key={k} className="fchip" aria-pressed={filter === k} onClick={() => setFilter(k)} data-testid={`filter-${k}`}>
              {l}{k !== "critical" && <span className="ct"> {count(k)}</span>}
            </button>
          ))}
        </div>
        <div className="row right" role="group" aria-label="Units" style={{ gap: 6 }}>
          <span className="small muted">Units</span>
          <button className="fchip" aria-pressed={unit === "crore"} onClick={() => setUnit("crore")}>₹ crore</button>
          <button className="fchip" aria-pressed={unit === "million"} onClick={() => setUnit("million")}>₹ million</button>
        </div>
      </div>

      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 0.95fr) minmax(0, 1.45fr)", alignItems: "start" }}>
        <section className="card" aria-label="Fields" style={{ overflow: "hidden" }}>
          <div className="vhead" aria-hidden><span>Field</span><span className="r">Value</span><span>Source</span><span>Status</span></div>
          {list.length === 0 ? <Empty title="No field matches.">{needle ? "Clear the search or choose another filter." : "Nothing in this filter."}</Empty> : (
            <div ref={scroller} className="vlist" style={{ height: "calc(100vh - 250px)", minHeight: 420 }} role="listbox" aria-label="Fields" tabIndex={0}
                 aria-activedescendant={current ? `row-${current.field_id}` : undefined}
                 onKeyDown={(e) => {
                   if (e.key === "ArrowDown" || e.key === "j") { e.preventDefault(); move(1); }
                   if (e.key === "ArrowUp" || e.key === "k") { e.preventDefault(); move(-1); }
                   if (e.key === "Enter") { e.preventDefault(); document.getElementById("detail-primary")?.focus(); }
                 }}>
              <div style={{ height: v.getTotalSize(), position: "relative" }}>
                {v.getVirtualItems().map((it) => {
                  const r = rows[it.index];
                  const style = { position: "absolute" as const, top: 0, left: 0, right: 0, transform: `translateY(${it.start}px)` };
                  if ("g" in r) return <div key={`g-${r.g}`} ref={v.measureElement} data-index={it.index} className="vgrp" style={style}>{r.g}</div>;
                  const f = r.f, st = fieldStatus(f, conflicted.has(f.field_id));
                  return (
                    <div key={f.field_id} id={`row-${f.field_id}`} ref={v.measureElement} data-index={it.index} role="option" aria-selected={current?.field_id === f.field_id}
                         className="vrow" style={style} onClick={() => setSel(f.field_id)} onMouseEnter={() => prefetchPage(qc, runId, f.source)} data-testid="field-row">
                      <span><span className="nm">{f.field_name}</span>{f.period && <span className="xs muted">{periodLabel(f.period)}</span>}</span>
                      <span className="r num nm">{nf(f) ? "—" : f.masked ? "•••" : listValue(f, unit)}</span>
                      <span className="src">{f.source?.page ? srcLabel(run, f) : "—"}</span>
                      <span><Status s={st.s} /></span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </section>
        {current ? <Detail key={current.field_id} f={current} queue={queue} conflicted={conflicted.has(current.field_id)} onGo={setSel} exc={(exc.data?.items || []) as any[]} />
          : <section className="card"><Empty title="Choose a field">Select a row to see its value beside its page.</Empty></section>}
      </div>
    </div>
  );
}

function Detail({ f, queue, conflicted, onGo, exc }: { f: any; queue: any[]; conflicted: boolean; onGo: (id: string) => void; exc: any[] }) {
  const { run, runId, view, href } = useRun();
  const { user, unit, toast } = useSession();
  const [dlg, setDlg] = useState<null | "correct" | "na" | "comment">(null);
  const [val, setVal] = useState("");
  const [why, setWhy] = useState("");
  const act = useAction(runId, (r, a) => {
    if (a.kind === "comment") toast("Comment added");
    else if (a.kind === "accept") toast(`Confirmed ${f.field_name}`);
    else toast(summariseImpact(r as any));
    setDlg(null);
  }, (m) => toast(m));
  const readOnly = !!view || user!.role === "auditor" || user!.role === "approver";
  const st = fieldStatus(f, conflicted);
  const s = f.source;
  const qi = queue.findIndex((x) => x.field_id === f.field_id);
  const step = (d: number) => {
    const base = qi >= 0 ? qi : d > 0 ? -1 : queue.length;
    const n = queue[base + d];
    if (n) onGo(n.field_id);
  };
  const doc = run.documents.find((d: any) => d.filename === s?.file);
  const uses = usedBy(run, f.field_id);
  const related = exc.filter((e) => String(e.subject).split(", ").includes(f.field_id));
  const missing = nf(f);
  const canAccept = !readOnly && !missing && !isCorrected(f) && f.review?.kind !== "accept";
  const openCorrect = (value?: string, reason?: string) => { setVal(value ?? (missing ? "" : String(f.value))); setWhy(reason ?? ""); setDlg("correct"); };
  const publicRhp = run.documents.some((d: any) => d.doc_type === "rhp" && d.confidentiality === "Public");
  const find = async () => {
    try { await api(rq(`/api/facts/${encodeURIComponent(f.field_id)}/find`, runId), { method: "POST" }); toast("Model answer queued for review: it changes nothing until a person applies it"); }
    catch (e: any) { toast(e.message); }
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (dlg || (e.target as HTMLElement)?.closest("input,textarea,select") || e.altKey || e.metaKey || e.ctrlKey) return;
      if (e.key === "c" && canAccept) { e.preventDefault(); act.mutate({ kind: "accept", field: f.field_id }); }
      if (e.key === "e" && !readOnly) { e.preventDefault(); openCorrect(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  return (
    <section className="card" aria-labelledby="fh" data-testid="detail">
      <div className="card-h">
        <h2 id="fh">{f.field_name}</h2>
        <Status s={st.s} tag={st.tag} />
        {f.criticality === "critical" && <span className="tag">CRITICAL FIELD</span>}
        <div className="actions">
          <span className="small muted num">{qi >= 0 ? `${qi + 1} of ${queue.length} to review` : `${queue.length} to review`}</span>
          <button className="btn sm" onClick={() => step(-1)} disabled={qi === 0 || !queue.length} aria-label="Previous field to review">←</button>
          <button className="btn sm" onClick={() => step(1)} disabled={qi === queue.length - 1 || !queue.length} aria-label="Next field to review">→</button>
        </div>
      </div>
      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1.25fr) minmax(0, 1fr)", gap: 0 }}>
        <div className="card-b" style={{ borderRight: "1px solid var(--line-2)" }}>
          <p className="small muted" style={{ marginBottom: 10 }}>
            {s?.page ? <>{srcLabel(run, f).split(" p.")[0]} · {s.section || f.rhp_section} · page {s.page}{doc?.pages ? ` of ${doc.pages}` : ""}{s.printed_page ? ` (printed ${s.printed_page})` : ""}</> : "Not located in the documents"}
          </p>
          <PageView run={runId} src={s} height={520} />
        </div>
        <div className="card-b stack">
          <div>
            <div className="k">Extracted value</div>
            <div className={"bigval num" + (missing ? " muted" : "") + (!missing && f.unit == null && String(f.value).length > 14 ? " text" : "")} data-testid="field-value">{missing ? "NOT FOUND" : f.masked ? "•••" : fmtFact(f.value, f.unit, unit)}</div>
            {missing && <div className="small muted">Not estimated. Find it in the RHP and correct it with a reason, or ask the model on the public pages.</div>}
            {f.formula && <div className="small muted num">= {f.formula}</div>}
            {isCorrected(f) && <div className="small muted">Original {fmtFact(f.original_value, f.unit, unit)} · {f.review.by}: {f.review.reason}</div>}
          </div>
          <dl className="kv">
            <div><dt>Unit on page</dt><dd>{f.unit_declared || f.unit_seen || f.unit || "—"}</dd></div>
            <div><dt>Period</dt><dd>{f.period ? periodLabel(f.period) : "—"}</dd></div>
            <div><dt>Confidence</dt><dd className="num">{f.confidence != null ? `${Math.round(f.confidence * 100)}%` : "—"} · {f.extractor}{f.agreement && f.agreement !== "single_source" ? ` · ${f.agreement.replace(/_/g, " ")}` : ""}</dd></div>
            <div><dt>Why</dt><dd className="small">{f.note || "—"}</dd></div>
          </dl>
          {s?.snippet && <div><div className="k">Verbatim quote</div><div className="quote">&ldquo;{s.snippet}&rdquo;</div></div>}
          {f.suggestion && (
            <div className="banner info" style={{ display: "block" }}>
              <b>Model answer</b> · <span className="small muted">{f.suggestion.model} · asked by {f.suggestion.by} · goes to review, never applied by itself</span>
              {f.suggestion.value ? <div className="small" style={{ marginTop: 6 }}>
                <b className="num">{f.suggestion.value}</b> · p.{f.suggestion.page} · quote {f.suggestion.quote_verified ? "found on the page" : "NOT found on the page"}
                {!readOnly && <div style={{ marginTop: 6 }}><button className="btn sm" onClick={() => openCorrect(f.suggestion.value, `Model answer checked against p.${f.suggestion.page} of ${f.suggestion.document}`)}>Use this value (correction with reason)</button></div>}
              </div> : <div className="small">The model did not find it on the pages it was sent ({(f.suggestion.pages_sent || []).join(", ") || "none"}).</div>}
            </div>
          )}
          <div className="row" style={{ flexWrap: "wrap" }}>
            <button id="detail-primary" className="btn primary" onClick={() => act.mutate({ kind: "accept", field: f.field_id })} disabled={!canAccept || act.isPending} data-testid="confirm">Confirm <kbd>C</kbd></button>
            <button className="btn" onClick={() => openCorrect()} disabled={readOnly || act.isPending} data-testid="correct">Correct value <kbd>E</kbd></button>
            {missing && <button className="btn" onClick={find} disabled={readOnly || !f.model_findable || !publicRhp}
              title={!f.model_findable ? "The model path does not cover this field" : !publicRhp ? "Only Public documents can go to an external model" : "Sends only this field's relevant public RHP pages; the answer goes to review"}>Search with model</button>}
          </div>
          <div className="row" style={{ gap: 16 }}>
            <button className="linkish small" onClick={() => { setWhy(""); setDlg("comment"); }} disabled={user!.role === "auditor"}>Add comment</button>
            {!readOnly && <button className="linkish small" onClick={() => { setWhy(""); setDlg("na"); }}>Mark N.A.</button>}
          </div>
          {readOnly && <p className="xs muted">{view ? "Viewing an earlier version: read-only." : `The ${user!.role} role cannot change values here.`}</p>}
          <div style={{ borderTop: "1px solid var(--line-2)", paddingTop: 10 }} className="small">
            {uses.length ? <>Used by: {uses.slice(0, 3).map((m, i) => <span key={m.metric_id}>{i ? ", " : ""}<Link href={href(`/analysis?m=${encodeURIComponent(m.metric_id)}`)}>{m.metric}</Link></span>)}
              {uses.length > 3 && <> · <Link href={href(`/analysis?uses=${encodeURIComponent(f.field_id)}`)}>{uses.length} metrics</Link></>}</>
              : <span className="muted">Not used by any calculation.</span>}
            {related.map((e) => <div key={e.exc_id} style={{ marginTop: 6 }}><Link href={href(`/exceptions?e=${encodeURIComponent(e.exc_id)}`)}>{e.exc_id}</Link> <span className="muted">{e.status} · {e.type.replace(/_/g, " ")}</span></div>)}
          </div>
        </div>
      </div>
      {dlg && (
        <Modal title={dlg === "correct" ? `Correct value: ${f.field_name}` : dlg === "na" ? `Mark not applicable: ${f.field_name}` : `Comment on ${f.field_name}`} onClose={() => setDlg(null)}
          footer={<><button className="btn" onClick={() => setDlg(null)}>Cancel</button>
            <button className="btn primary" data-testid="save" disabled={why.trim().length < (dlg === "comment" ? 2 : 5) || act.isPending || (dlg === "correct" && !val.trim())}
              onClick={() => act.mutate(dlg === "correct" ? { kind: "correct", field: f.field_id, value: val.trim(), reason: why.trim() }
                : dlg === "na" ? { kind: "na", field: f.field_id, reason: why.trim() } : { kind: "comment", subject: f.field_id, text: why.trim() })}>
              {act.isPending ? "Saving…" : "Save"}</button></>}>
          {dlg !== "comment" && <p className="small muted">The original stays in the record. Saving creates version {run.state.current_version + 1}; the calculations, policy checks, note sections and Working tabs that use this value turn STALE until regenerated, and an approver who did not make the change approves it.</p>}
          {dlg === "correct" && <Field label="New value" hint={f.unit && f.unit !== "text" ? `Unit ${f.unit}: the full number in base units (₹, shares), not crore` : undefined}>
            <input data-autofocus value={val} onChange={(e) => setVal(e.target.value)} data-testid="new-value" /></Field>}
          <Field label={dlg === "comment" ? "Comment" : "Reason (required)"}><textarea data-autofocus={dlg !== "correct" ? "" : undefined} rows={3} value={why} onChange={(e) => setWhy(e.target.value)} data-testid="reason" /></Field>
        </Modal>
      )}
    </section>
  );
}
