"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useDraft, useRun } from "@/components/RunContext";
import { ErrorState, Loading, PageHead } from "@/components/Shell";
import { periodLabel, STATUS_TONE } from "@/lib/format";
import { api, blobUrl } from "@/lib/api";

/* The IC note reads as one section at a time: an overview table first, then each section as
   summary → tables. Items that vary by period or by price point are laid out as a grid
   (rows = measure, columns = period / floor-cap) instead of one row per value. */

type Item = { label: string; value: any; source?: string; fid?: string; status?: string; formula?: string; mid?: string };
const POLICY_LABEL: Record<string, string> = { PASS: "Pass", FAIL: "Fail", CONDITIONAL: "Conditional", MANUAL_REVIEW: "Manual review" };
const ATTN: Record<string, string> = { needs_review: "Needs review", conflict: "Conflict", rejected: "Rejected" };
const FILES: [RegExp, string][] = [[/^IC_Note/, "Investment committee note"], [/^IPO_Working/, "IPO working: data, calculations, policy tests"],
  [/^Exception_Report/, "Exception report"], [/^Audit_Trail/, "Audit trail with hash chain"]];
const FORMAT: Record<string, string> = { xlsx: "Excel", docx: "Word", pdf: "PDF", md: "Markdown" };
const kb = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`);
const missing = (v: any) => v === null || v === undefined;

/** Column of a grid item: its period (from the id) or its price point (floor / cap in the label). */
function axis(it: Item): { kind: "period" | "price"; col: string; base: string } | null {
  const id = it.fid || it.mid || "";
  if (id.includes("@")) {
    const raw = id.split("@")[1], col = periodLabel(raw) || raw;
    return { kind: "period", col, base: it.label.replace(col, "").replace(raw, "").replace(/\s{2,}/g, " ").trim() };
  }
  const m = /^(.*?)\s*(?:@|–)\s*(floor|cap)\b(.*)$/i.exec(it.label);
  return m ? { kind: "price", col: m[2][0].toUpperCase() + m[2].slice(1).toLowerCase(), base: (m[1] + m[3]).replace(/\s{2,}/g, " ").trim() } : null;
}

type Grid = { kind: "period" | "price"; cols: string[]; rows: { base: string; cells: Record<string, Item> }[] };
/** Split a section's items into grids (a measure seen in 2+ columns), peers, risk factors and plain key-value rows. */
function layout(items: Item[]) {
  const groups = new Map<string, { kind: "period" | "price"; base: string; cells: Record<string, Item>; order: string[] }>();
  for (const it of items) {
    const a = axis(it); if (!a) continue;
    const k = a.kind + "|" + a.base;
    const g = groups.get(k) || { kind: a.kind, base: a.base, cells: {}, order: [] };
    if (!g.cells[a.col]) { g.cells[a.col] = it; g.order.push(a.col); }
    groups.set(k, g);
  }
  const inGrid = new Set<Item>(); const grids: Grid[] = [];
  for (const kind of ["period", "price"] as const) {
    const gs = [...groups.values()].filter((g) => g.kind === kind && g.order.length >= 2);
    if (!gs.length) continue;
    const cols: string[] = [];
    gs.forEach((g) => g.order.forEach((c) => !cols.includes(c) && cols.push(c)));
    if (kind === "price") cols.sort((a, b) => (a === "Floor" ? -1 : b === "Floor" ? 1 : 0));
    gs.forEach((g) => Object.values(g.cells).forEach((it) => inGrid.add(it)));
    grids.push({ kind, cols, rows: gs.map((g) => ({ base: g.base, cells: g.cells })) });
  }
  const rest = items.filter((it) => !inGrid.has(it));
  return {
    grids,
    peers: rest.filter((it) => it.fid?.startsWith("peer_pe_row_")),
    risks: rest.filter((it) => it.fid?.startsWith("risk_")),
    kv: rest.filter((it) => !it.fid?.startsWith("peer_pe_row_") && !it.fid?.startsWith("risk_")),
  };
}

function Val({ v, n }: { v: any; n?: boolean }) {
  if (missing(v)) return <span className="nf">NOT FOUND</span>;
  return <span className={n ? "tabular" : undefined}>{String(v)}</span>;
}

/** Long verbatim text: three lines, then "Show more". */
function LongText({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  if (text.length <= 240) return <>{text}</>;
  return (
    <>
      <span className={open ? undefined : "clamp"}>{text}</span>
      <button className="linkish more" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "Show less" : "Show more"}</button>
    </>
  );
}

/** Where a value comes from: a cited page (fact) or a formula (calculation), each linking to its workspace. */
function Basis({ it }: { it: Item }) {
  if (it.mid !== undefined)
    return <span className="basis"><span className="lab calc">Calc</span><Link href={`/deal/calculations?m=${encodeURIComponent(it.mid)}`}>{it.formula || "formula"}</Link></span>;
  return (
    <span className="basis"><span className="lab fact">Fact</span>
      <span>{it.fid ? <Link href={`/deal/evidence?f=${encodeURIComponent(it.fid)}`}>{it.source || "source"}</Link> : it.source}
        {it.status && ATTN[it.status] && <span className={`chip ${STATUS_TONE[it.status]}`} style={{ marginLeft: 6 }}>{ATTN[it.status]}</span>}</span>
    </span>
  );
}

/** A fact's cited page, linking to the evidence viewer; flags values still awaiting a reviewer. */
function Source({ it }: { it: Item }) {
  return (
    <>
      {it.fid ? <Link className="quiet" href={`/deal/evidence?f=${encodeURIComponent(it.fid)}`}>{it.source || "source"}</Link> : it.source}
      {it.status && ATTN[it.status] && <span className={`chip ${STATUS_TONE[it.status]}`} style={{ marginLeft: 6 }}>{ATTN[it.status]}</span>}
    </>
  );
}

function GridTable({ g }: { g: Grid }) {
  return (
    <div className="tbl">
      <h3 className="tt">{g.kind === "period" ? "By period" : "Across the price band"}</h3>
      <table>
        <thead><tr><th>Measure</th>{g.cols.map((c) => <th key={c} className="num">{c}</th>)}<th className="hide-sm">Basis</th></tr></thead>
        <tbody>{g.rows.map((r) => {
          const its = Object.values(r.cells); const first = its[0];
          const srcs = [...new Set(its.map((i) => (i.mid !== undefined ? i.formula : i.source)).filter(Boolean))];
          const link = first.mid !== undefined ? `/deal/calculations?m=${encodeURIComponent(first.mid)}` : `/deal/evidence?f=${encodeURIComponent(first.fid || "")}`;
          return (
            <tr key={r.base}>
              <td>{r.base}</td>
              {g.cols.map((c) => <td key={c} className="num nowrap">{r.cells[c] ? <b><Val v={r.cells[c].value} n /></b> : <span className="muted" title="Not part of this section">—</span>}</td>)}
              <td className="small hide-sm"><span className="basis"><span className={`lab ${first.mid !== undefined ? "calc" : "fact"}`}>{first.mid !== undefined ? "Calc" : "Fact"}</span><Link href={link}>{srcs.join(" · ")}</Link></span></td>
            </tr>
          );
        })}</tbody>
      </table>
    </div>
  );
}

function Section({ s, i, total, row, policy, user, setStatus, go, names }: any) {
  const items: Item[] = [...s.facts, ...s.calcs];
  const { grids, peers, risks, kv } = layout(items);
  // a narrative paragraph that only repeats a fact shown in the table is not shown twice
  const factText = s.facts.map((f: Item) => String(f.value ?? "").slice(0, 120)).filter((t: string) => t.length > 40);
  const narrative: string[] = s.narrative.filter((n: string) => !factText.some((t: string) => n.replace(/^Industry overview: /, "").startsWith(t)));
  const avg = kv.filter((it) => /peer average/i.test(it.label));
  const kvRest = peers.length ? kv.filter((it) => !avg.includes(it)) : kv;
  const kvFacts = kvRest.filter((it) => it.mid === undefined), kvCalcs = kvRest.filter((it) => it.mid !== undefined);
  return (
    <section className="card stack" aria-labelledby={"sec-h"} style={{ gap: 18 }}>
      <div className="sec-head">
        <div>
          <div className="eyebrow">Section {i + 1} of {total}</div>
          <h2 id="sec-h" style={{ margin: 0 }}>{s.name}</h2>
        </div>
        {s.human_only ? <span className="lab human">Human only</span>
          : <span className={`chip ${s.status === "reviewed" ? "pass" : s.status === "returned" ? "fail" : ""}`}>{s.status === "draft" ? "Draft" : s.status === "reviewed" ? "Reviewed" : s.status === "returned" ? "Returned" : s.status}</span>}
        {s.policy ? <span className="small muted tabular">{policy.tests.length} policy tests</span>
          : row && <span className="small muted tabular">{row.populated_items}/{row.items} items populated</span>}
        {!s.human_only && (
          <div className="right row wrap">
            <button onClick={() => setStatus(s.name, "reviewed")} disabled={user?.role !== "reviewer"} title={user?.role !== "reviewer" ? "Reviewer role only" : undefined}>Mark reviewed</button>
            <button onClick={() => setStatus(s.name, "returned")} disabled={user?.role !== "reviewer"} title={user?.role !== "reviewer" ? "Reviewer role only" : undefined}>Return</button>
          </div>
        )}
      </div>

      {s.human_only ? (
        <div className="stack">
          <div className="summary"><div className="sum-h"><span className="lab human">Human only</span></div><p>{s.narrative[0]}</p></div>
          <table>
            <thead><tr><th>Field</th><th>Completed by</th></tr></thead>
            <tbody>{["Decision (subscribe / do not subscribe / partial)", "Amount and investor category", "Conditions and exit triggers", "Approved by (IC) and date"].map((l) => (
              <tr key={l}><td>{l}</td><td className="muted">Investment Committee members, outside the system</td></tr>))}</tbody>
          </table>
        </div>
      ) : (
        <>
          {narrative.length > 0 && (
            <div className="summary">
              <div className="sum-h"><span className="lab ai">{s.observations ? "System observations" : "Summary"}</span>
                <span className="small muted">{s.observations ? "rule-based, reviewer to confirm" : "assembled from the records below; no new numbers"}</span></div>
              {s.observations ? <ul>{narrative.map((n, k) => <li key={k}>{n}</li>)}</ul> : narrative.map((n, k) => <p key={k}>{n}</p>)}
            </div>
          )}

          {grids.map((g) => <GridTable key={g.kind} g={g} />)}

          {peers.length > 0 && (
            <div className="tbl">
              <h3 className="tt">Listed peers</h3>
              <table>
                <thead><tr><th>Peer</th><th className="num">P/E (x)</th><th>Source</th></tr></thead>
                <tbody>
                  {peers.map((p) => <tr key={p.fid}><td>{p.label.replace(/^Peer P\/E\s*[–-]\s*/, "").replace(/\s*\(x\)$/, "")}</td><td className="num"><b><Val v={p.value} n /></b></td><td className="small"><Basis it={p} /></td></tr>)}
                  {avg.map((a) => <tr key={a.label} className="total"><td>{a.label.replace(/\s*\(x\)$/, "")}</td><td className="num"><b><Val v={a.value} n /></b></td><td className="small"><Basis it={a} /></td></tr>)}
                </tbody>
              </table>
            </div>
          )}

          {risks.length > 0 && (
            <div className="tbl">
              <h3 className="tt">Risk factors, as printed in the RHP</h3>
              <table>
                <thead><tr><th className="num" style={{ width: 36 }}>#</th><th>Risk factor</th><th>Source</th></tr></thead>
                <tbody>{risks.map((r) => <tr key={r.fid}><td className="num muted tabular">{r.label.replace(/\D+/g, "")}</td><td><Val v={r.value} /></td><td className="small nowrap"><Source it={r} /></td></tr>)}</tbody>
              </table>
            </div>
          )}

          {kvFacts.length > 0 && (
            <div className="tbl">
              <h3 className="tt">From the documents{grids.length || peers.length || risks.length ? " · other items" : ""}</h3>
              <table>
                <thead><tr><th style={{ width: "30%" }}>Item</th><th>Value</th><th style={{ width: "28%" }}>Source</th></tr></thead>
                <tbody>{kvFacts.map((it) => (
                  <tr key={it.label}><td>{it.label}</td>
                    <td>{missing(it.value) ? <Val v={null} /> : <LongText text={String(it.value)} />}</td>
                    <td className="small"><Source it={it} /></td></tr>))}</tbody>
              </table>
            </div>
          )}

          {kvCalcs.length > 0 && (
            <div className="tbl">
              <h3 className="tt">Calculated by the engine{grids.length ? " · other metrics" : ""}</h3>
              <table>
                <thead><tr><th style={{ width: "30%" }}>Metric</th><th className="num" style={{ width: 130 }}>Value</th><th className="hide-sm">Formula</th></tr></thead>
                <tbody>{kvCalcs.map((it) => (
                  <tr key={it.label}><td>{it.label}</td>
                    <td className="num nowrap"><b><Val v={it.value} n /></b></td>
                    <td className="small hide-sm"><Link className="quiet" href={`/deal/calculations?m=${encodeURIComponent(it.mid || "")}`}>{it.formula}</Link></td></tr>))}</tbody>
              </table>
            </div>
          )}

          {s.policy && (
            <div className="tbl">
              <div className="row"><h3 className="tt">Policy tests</h3><Link className="small right" href="/deal/policy">Open policy checks →</Link></div>
              <table>
                <thead><tr><th>Rule</th><th>Threshold</th><th>Actual</th><th>Status</th></tr></thead>
                <tbody>{policy.tests.map((t: any) => (
                  <tr key={t.rule_id}>
                    <td><span className="muted tabular">{t.rule_id.split("_")[0]}</span> {t.rule}</td>
                    <td className="small tabular">{t.threshold}</td><td className="small tabular">{t.actual}</td>
                    <td><span className={`chip ${/monitoring/i.test(t.rule) ? "ai" : STATUS_TONE[t.status]}`}>{/monitoring/i.test(t.rule) ? `Monitoring · ${(POLICY_LABEL[t.status] || t.status).toLowerCase()}` : POLICY_LABEL[t.status] || t.status}</span></td>
                  </tr>))}</tbody>
              </table>
            </div>
          )}
        </>
      )}

      <div className="sec-nav">
        <button onClick={() => go(i - 1)}>← {i === 0 ? "Overview" : `${i}. ${names[i - 1]}`}</button>
        {i + 1 < total && <button className="right" onClick={() => go(i + 1)}>{i + 2}. {names[i + 1]} →</button>}
      </div>
    </section>
  );
}

export default function Note() {
  const { refresh, toast, user } = useRun();
  const [data, setData] = useState<any>(null);
  const [files, setFiles] = useState<any[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sel, setSel] = useDraft<number>("note.sel", -1); // -1 = overview
  const load = () => { api("/api/note").then(setData).catch((e) => setErr(e.message)); api("/api/outputs").then(setFiles).catch(() => {}); };
  useEffect(load, []);
  const rail = useRef<HTMLElement>(null);
  useEffect(() => { // phones: the rail is a horizontal strip; keep the open section in view (scrolls the strip only)
    const r = rail.current, b = r?.querySelector<HTMLElement>('[aria-current="true"]');
    if (r && b && r.scrollWidth > r.clientWidth) r.scrollLeft = b.offsetLeft - (r.clientWidth - b.offsetWidth) / 2;
  });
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
  const secs: any[] = data.sections;
  const rowOf = (n: string) => c.rows.find((r: any) => r.section === n);
  const names = secs.map((s) => s.name);
  const system = secs.filter((s) => !s.human_only);
  const reviewed = system.filter((s) => s.status === "reviewed").length;
  const nf = new Set(secs.flatMap((s) => [...s.facts, ...s.calcs]).filter((x: Item) => missing(x.value)).map((x: Item) => x.fid || x.mid || x.label));
  const cur = sel >= 0 && sel < secs.length ? sel : -1;
  const go = (k: number) => { setSel(k); window.scrollTo({ top: 0, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); };
  const dot = (s: any) => (s.human_only ? "human" : s.status === "reviewed" ? "pass" : s.status === "returned" ? "fail" : "");

  return (
    <div className="stack">
      <PageHead eyebrow="Output · investment committee note" title="IC note builder"
        lede="Ten sections assembled from cited facts and engine calculations, in the same structure as the Word note. Read the overview, open a section, then mark it reviewed or return it. The recommendation is completed by the Investment Committee.">
        <div className="right row wrap">
          <button onClick={regen} disabled={busy || user?.role === "auditor"}>{busy ? "Regenerating…" : "Regenerate outputs"}</button>
          <button className="primary" onClick={approve} disabled={user?.role !== "approver"} title="Approver only; maker ≠ checker">Approve draft for IC</button>
        </div>
      </PageHead>

      <div className="note">
        <nav className="card rail" aria-label="Note sections" ref={rail}>
          <button aria-current={cur === -1 ? "true" : undefined} onClick={() => go(-1)}><span className="n">≡</span><span>Overview</span><span /></button>
          {secs.map((s, i) => {
            const r = rowOf(s.name);
            return (
              <button key={s.name} aria-current={cur === i ? "true" : undefined} onClick={() => go(i)}>
                <span className="n tabular">{i + 1}</span><span className="nm">{s.name}</span>
                <span className="meta">{r && !s.policy && <span className="tabular">{r.populated_items}/{r.items}</span>}<i className={`dot ${dot(s)}`} aria-label={s.human_only ? "human only" : s.status} /></span>
              </button>
            );
          })}
        </nav>

        <div className="stack" style={{ minWidth: 0 }}>
          {cur === -1 ? (
            <>
              <div className="grid g4 stats">
                <div className="card stat"><span className="small muted">Sections populated</span><b className="tabular">{c.sections_populated}/{c.sections_system}</b><span className="small muted">system sections, ≥75% of items</span></div>
                <div className="card stat"><span className="small muted">Items populated</span><b className="tabular">{c.item_populated_pct}%</b><span className="small muted tabular">{c.items_populated} of {c.items_total} facts and calculations</span></div>
                <div className="card stat"><span className="small muted">Sections reviewed</span><b className="tabular">{reviewed}/{system.length}</b><span className="small muted">marked by a reviewer</span></div>
                <div className="card stat"><span className="small muted">Not found</span><b className="tabular">{nf.size}</b><span className="small muted">items shown as NOT FOUND, never filled</span></div>
              </div>

              <div className="card flush">
                <h2>Sections</h2>
                <table className="click-rows">
                  <thead><tr><th className="num" style={{ width: 40 }}>#</th><th>Section</th><th className="hide-sm">Contents</th><th className="num">Populated</th><th>Review status</th><th className="hide-sm" /></tr></thead>
                  <tbody>{secs.map((s, i) => {
                    const r = rowOf(s.name);
                    const parts = s.human_only ? ["Completed by the IC"] : [s.facts.length && `${s.facts.length} facts`, s.calcs.length && `${s.calcs.length} calculations`, s.policy && `${data.policy.tests.length} policy tests`, s.observations && "observations"].filter(Boolean);
                    return (
                      <tr key={s.name} className="clickable" onClick={() => go(i)}>
                        <td className="num muted tabular">{i + 1}</td>
                        <td><button className="linkish" onClick={(e) => { e.stopPropagation(); go(i); }}>{s.name}</button></td>
                        <td className="small muted hide-sm">{parts.join(" · ")}</td>
                        <td className="num tabular">{r ? <span className={r.populated ? undefined : "nf"}>{r.populated_items}/{r.items}</span> : "—"}</td>
                        <td>{s.human_only ? <span className="lab human">Human only</span> : <span className={`chip ${s.status === "reviewed" ? "pass" : s.status === "returned" ? "fail" : ""}`}>{s.status === "draft" ? "Draft" : s.status === "reviewed" ? "Reviewed" : "Returned"}</span>}</td>
                        <td className="num small muted hide-sm">Open →</td>
                      </tr>
                    );
                  })}</tbody>
                </table>
              </div>

              <div className="stack">
                <div className="card flush">
                  <h2>Generated files</h2>
                  {files.length === 0 ? <p className="muted small" style={{ padding: "0 20px 18px" }}>No files yet. Regenerate outputs to build them from the current run.</p> : (
                    <table>
                      <thead><tr><th>File</th><th className="hide-sm">Contents</th><th className="hide-sm">Format</th><th className="num">Size</th></tr></thead>
                      <tbody>{files.map((f) => (
                        <tr key={f.name}>
                          <td className="nowrap"><button className="linkish dl" onClick={() => download(f.name)}>{f.name}</button></td>
                          <td className="small muted hide-sm">{FILES.find(([re]) => re.test(f.name))?.[1] || ""}</td>
                          <td className="small hide-sm">{FORMAT[f.name.split(".").pop() || ""] || ""}</td>
                          <td className="num small tabular muted nowrap">{kb(f.bytes)}</td>
                        </tr>))}</tbody>
                    </table>
                  )}
                </div>
                <div className="card flush">
                  <h2>How to read the note</h2>
                  <table>
                    <tbody>
                      <tr><td style={{ width: 130 }}><span className="lab fact">Fact</span></td><td className="small">Extracted from a document, verbatim-verified, cited to a page. Click the source to see it.</td></tr>
                      <tr><td><span className="lab calc">Calc</span></td><td className="small">Computed by the Decimal engine from cited facts. Click the formula to see inputs.</td></tr>
                      <tr><td><span className="lab ai">Summary</span></td><td className="small">Narrative assembled from the records in the section; it adds no new numbers.</td></tr>
                      <tr><td><span className="lab human">Human only</span></td><td className="small">Recommendation fields. Completed by the Investment Committee, never by the system.</td></tr>
                      <tr><td><span className="nf">NOT FOUND</span></td><td className="small">The value was not located in the documents. It is never estimated.</td></tr>
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : (
            <Section key={cur} s={secs[cur]} i={cur} total={secs.length} row={rowOf(secs[cur].name)} policy={data.policy}
              user={user} setStatus={setStatus} go={go} names={names} />
          )}
        </div>
      </div>
    </div>
  );
}
