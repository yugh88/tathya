// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { AnchorQuality } from "@/components/AnchorQuality";
import { srcLabel } from "@/components/Facts";
import { useRun } from "@/components/RunContext";
import { useSession } from "@/components/Session";
import { Status } from "@/components/Status";
import { ErrorState, Loading, PageHead } from "@/components/ui";
import { useRegenerate } from "@/components/Workspace";
import { fmtFact, periodLabel } from "@/lib/format";
import type { Status as S } from "@/lib/status";
import { isCorrected } from "@/lib/status";
import { useExceptions } from "@/lib/store";

const GROUPS: [string, RegExp][] = [
  ["Growth & margins", /^(revenue|pat_growth|pat_cagr|pat_margin|pat_stub|ebitda_growth|ebitda_margin|ebitda$|ebit$)/],
  ["Leverage & returns", /^(de_ratio|net_debt|borrowings|interest_cover|roe|roce|avg_equity|cap_employed|inventory_days|receivable_days)/],
  ["Valuation", /^(pe_|pb_|ps_|ev_|mcap_|peer_)/],
  ["Issue & shareholding", /^(issue_size|offer_shares|net_offer|fresh_proceeds|ofs_|promoter_|public_post|free_float|qib_portion|lot_value)/],
  ["Anchor & allocation", /^(anchor_|bank_|issuer_exposure|annual_ipo|cme_|industry_group)/],
];
const groupOf = (id: string) => GROUPS.find(([, re]) => re.test(id))?.[0] || "Other";
const base = (id: string) => id.split("@")[0];
const periodOf = (id: string) => id.split("@")[1] || null;

function rawNum(v: string, unit: string | null) {
  const n = Number(v);
  if (!Number.isFinite(n)) return v;
  if (unit === "INR" && Math.abs(n) >= 1e6) return (n / 1e7).toLocaleString("en-IN", { maximumFractionDigits: 2 });
  return n.toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

export default function Analysis() {
  const { run, runId, view, error, href } = useRun();
  const { unit } = useSession();
  const exc = useExceptions(runId, view);
  const regen = useRegenerate();
  const [basis, setBasis] = useState<"latest" | "all">("latest");
  const [sel, setSel] = useState<string | null>(null);
  const [uses, setUses] = useState<string | null>(null);
  useEffect(() => { const sp = new URLSearchParams(window.location.search); if (sp.get("m")) { setSel(sp.get("m")); setBasis("all"); } if (sp.get("uses")) { setUses(sp.get("uses")); setBasis("all"); } }, []);
  const openBlocks = useMemo(() => {
    const out = new Map<string, string[]>();
    for (const e of ((exc.data?.items || []) as any[])) if (e.status === "open") for (const m of e.blocks.metrics) out.set(m, [...(out.get(m) || []), e.exc_id]);
    return out;
  }, [exc.data]);
  if (error) return <ErrorState msg={error} />;
  if (!run) return <Loading rows={10} />;
  const stale: string[] = run.state.stale.metrics;
  const fys = [...new Set(run.metrics.map((m: any) => periodOf(m.metric_id)).filter((p: any) => p && /^FY\d{4}$/.test(p)))].sort() as string[];
  const latest = fys[fys.length - 1];
  const usesField = (m: any, fid: string): boolean => (m.inputs || []).some((i: any) => i.field_id === fid || (run.metrics.find((x: any) => x.metric_id === i.field_id) && usesField(run.metrics.find((x: any) => x.metric_id === i.field_id), fid)));
  const visible = (run.metrics as any[]).filter((m) => {
    if (uses) return usesField(m, uses);
    const p = periodOf(m.metric_id);
    return basis === "all" || !p || !/^FY\d{4}$/.test(p) || p === latest;
  });
  const statusOf = (m: any): { s: S; tag?: string } => {
    if (stale.includes(m.metric_id)) return { s: "STALE", tag: "regenerate" };
    if (m.exception_status === "missing_input") return { s: "NOT FOUND", tag: "input missing" };
    if (m.exception_status !== "ok") return { s: "MANUAL REVIEW", tag: m.exception_status.replace(/_/g, " ") };
    if (openBlocks.has(m.metric_id)) return { s: "MANUAL REVIEW", tag: "depends on open exception" };
    if ((m.inputs || []).some((i: any) => run.facts[i.field_id] && isCorrected(run.facts[i.field_id]))) return { s: "CALCULATED", tag: "input corrected" };
    return { s: "CALCULATED" };
  };
  const groups = GROUPS.map(([g]) => g).concat("Other").map((g) => [g, visible.filter((m) => groupOf(base(m.metric_id)) === g)] as const).filter(([, l]) => l.length);
  const current = run.metrics.find((m: any) => m.metric_id === sel) || visible[0];
  const dependOpen = visible.filter((m) => openBlocks.has(m.metric_id)).length;
  return (
    <div className="page">
      <PageHead title="Analysis" purpose="Deterministic calculations on unrounded values. Every result shows its formula and where each input came from.">
        {!uses && <div className="row" role="group" aria-label="Period basis" style={{ gap: 6 }}>
          <span className="small muted">Period basis</span>
          <button className="fchip" aria-pressed={basis === "latest"} onClick={() => setBasis("latest")}>{latest || "Latest"}</button>
          <button className="fchip" aria-pressed={basis === "all"} onClick={() => setBasis("all")}>All periods</button>
        </div>}
      </PageHead>
      {uses && <div className="banner info"><span>Showing the {visible.length} calculations that use <b>{run.facts[uses]?.field_name || uses}</b>.</span><span className="act"><button className="btn sm" onClick={() => { setUses(null); window.history.replaceState(null, "", window.location.pathname); }}>Show all</button></span></div>}
      {stale.length > 0 && !view && (
        <div className="banner warn" role="status"><span className="chip cond">STALE</span>
          <span><b>{stale.length} calculation{stale.length > 1 ? "s" : ""} use a value changed since version {run.state.derived_version}.</b> They show the earlier result until regenerated.</span>
          <span className="act"><button className="btn primary sm" onClick={regen.go} disabled={regen.busy || !regen.can}>{regen.busy ? "Regenerating…" : "Regenerate"}</button></span></div>
      )}
      {dependOpen > 0 && (
        <div className="banner warn" role="status">
          <span><b>{dependOpen} metric{dependOpen > 1 ? "s" : ""} depend on open exceptions.</b> They are shown, but will not appear as final in the outputs until the inputs are resolved.</span>
          <span className="act"><Link href={href("/exceptions")}>Go to exceptions →</Link></span>
        </div>
      )}
      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1.5fr) minmax(0, 1fr)", alignItems: "start" }}>
        <section className="card" aria-label="Calculations">
          <table data-testid="metrics">
            <thead><tr><th>Metric</th><th className="r">Result</th><th>Formula</th><th>Status</th></tr></thead>
            <tbody>
              {groups.map(([g, list]) => [
                <tr key={g} className="group"><td colSpan={4}>{g}</td></tr>,
                ...list.map((m) => {
                  const st = statusOf(m);
                  return (
                    <tr key={m.metric_id} className={"click" + (current?.metric_id === m.metric_id ? " sel" : "")} tabIndex={0} onClick={() => setSel(m.metric_id)}
                        onKeyDown={(k) => { if (k.key === "Enter") setSel(m.metric_id); }} aria-selected={current?.metric_id === m.metric_id} data-testid="metric-row" data-metric={m.metric_id}>
                      <td>{m.metric}{periodOf(m.metric_id) && !m.metric.includes(periodOf(m.metric_id)!.replace(/^AT-|^\dM-/, "").slice(0, 6)) && <div className="xs muted">{periodLabel(periodOf(m.metric_id))}</div>}</td>
                      <td className="r num"><b>{m.masked ? "•••" : m.exception_status === "ok" ? m.display : "—"}</b></td>
                      <td><code>{m.formula}</code></td>
                      <td><Status s={st.s} tag={st.tag} /></td>
                    </tr>
                  );
                }),
              ])}
            </tbody>
          </table>
        </section>
        {current && <Lineage m={current} st={statusOf(current)} open={openBlocks.get(current.metric_id) || []} unit={unit} />}
      </div>
      {!uses && <AnchorQuality />}
    </div>
  );
}

function Lineage({ m, st, open, unit }: { m: any; st: { s: S; tag?: string }; open: string[]; unit: any }) {
  const { run, href } = useRun();
  const sub = (m.inputs || []).map((i: any) => (i.value == null ? "—" : rawNum(String(i.value), i.unit))).join(" · ");
  return (
    <section className="card" aria-labelledby="lh" data-testid="lineage" style={{ position: "sticky", top: 64 }}>
      <div className="card-h"><h2 id="lh">{m.metric} · lineage</h2><Status s={st.s} tag={st.tag} /></div>
      <div className="card-b stack">
        <div>
          <div className="bigval num">{m.masked ? "•••" : m.exception_status === "ok" ? m.display : "not computed"}</div>
          <code style={{ display: "block", marginTop: 4 }}>{m.formula}</code>
          {!m.masked && sub && <code style={{ display: "block", color: "var(--muted)" }}>inputs: {sub}{m.exception_status === "ok" ? ` → ${rawNum(String(m.result), m.unit)}` : ""}</code>}
          {m.note && <p className="small muted" style={{ marginTop: 6 }}>{m.note}</p>}
        </div>
        <table>
          <thead><tr><th>Input</th><th className="r">Value</th><th>Source</th></tr></thead>
          <tbody>
            {(m.inputs || []).map((i: any, k: number) => {
              const f = run.facts[i.field_id];
              const sm = run.metrics.find((x: any) => x.metric_id === i.field_id);
              return (
                <tr key={k}>
                  <td>{i.name}{i.period && <span className="xs muted"> · {periodLabel(i.period)}</span>}
                    {open.length > 0 && f && (run.exceptions || []).some((e: any) => e.status === "open" && e.subject === i.field_id) && <div className="xs" style={{ color: "var(--fail)" }}>open exception</div>}
                    {f && isCorrected(f) && <div className="xs" style={{ color: "var(--rev)" }}>corrected by {f.review.by}{f.review.version ? `, v${f.review.version}` : ""}</div>}</td>
                  <td className="r num">{m.masked || i.value === "•••" ? "•••" : i.value == null ? "—" : fmtFact(i.value, i.unit, unit)}</td>
                  <td className="src">{f?.source?.page ? <Link href={href(`/evidence?f=${encodeURIComponent(i.field_id)}`)}>{srcLabel(run, f)}</Link>
                    : sm ? <Link href={href(`/analysis?m=${encodeURIComponent(sm.metric_id)}`)}>calc</Link> : i.source?.page ? `p.${i.source.page}` : "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <dl className="kv">
          <div><dt>Unit</dt><dd>{m.unit === "x" ? "times (x)" : m.unit === "INR" ? "₹ (shown in crore)" : m.unit || "—"}</dd></div>
          <div><dt>Period</dt><dd>{m.period ? periodLabel(m.period) : "—"}</dd></div>
          <div><dt>Rounding</dt><dd>display rounding only; the engine keeps <span className="num">{m.masked ? "•••" : String(m.result ?? "—")}</span></dd></div>
          <div><dt>Guards</dt><dd className="small">units match, periods comparable, denominator non-zero (and positive where required); otherwise withheld, never forced</dd></div>
        </dl>
        {open.length > 0 && <p className="small">Depends on {open.map((id, k) => <span key={id}>{k ? ", " : ""}<Link href={href(`/exceptions?e=${encodeURIComponent(id)}`)}>{id}</Link></span>)}.</p>}
      </div>
    </section>
  );
}
