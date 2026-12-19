// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, rq } from "@/lib/api";
import { useRun } from "@/components/RunContext";

type Cite = { fact: string; file: string; page: number; quote: string };
type AQ = {
  total_anchor_shares?: string;
  categories?: { category: string; label: string; shares: string; rows: number; pct: string }[];
  top_amc?: { pct: string; amcs: { name: string; rank: number; schemes: number; pct: string }[] };
  global_allocators?: { pct: string; matches: { name: string; rank: number; list: string; pct: string }[] };
  lockin?: { allotment_date: string; allotment_basis?: string; tranches: { pct_of_anchor: string; days: number; shares: string; pct_post_issue: string; release_date: string }[] };
  lines: { text: string; citations: Cite[] }[];
  note?: string;
};

const n = (s: string) => Number(s).toLocaleString("en-IN");

/** Anchor book quality from the public allocation data: descriptive, cited, never a score (GET /api/anchor-quality). */
export function AnchorQuality() {
  const { runId, view, href } = useRun();
  const [d, setD] = useState<AQ | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    api<AQ>(rq("/api/anchor-quality", runId, view)).then((x) => live && setD(x)).catch((e) => live && setErr(String(e.message || e)));
    return () => { live = false; };
  }, [runId, view]);
  const cite = (c: Cite, k: number) => (
    <Link key={k} href={href(`/evidence?f=${encodeURIComponent(c.fact)}`)} title={c.quote} className="xs">{c.file.replace(/\.pdf$/i, "")} p.{c.page}</Link>
  );
  return (
    <section className="card" aria-labelledby="aq-h" data-testid="anchor-quality" style={{ marginTop: 16 }}>
      <div className="card-h"><h2 id="aq-h">Anchor quality</h2><span className="xs muted">public allocation data · descriptive, not a score</span></div>
      <div className="card-b stack">
        {err && <p className="small" role="alert">Anchor quality could not be loaded: {err}</p>}
        {!d && !err && <p className="small muted">Loading…</p>}
        {d && !d.categories && <p className="small muted">{d.note || "No anchor allocation table in this run."}</p>}
        {d && d.categories && (
          <>
            <ul className="stack" style={{ margin: 0, paddingLeft: 18 }}>
              {d.lines.map((l, i) => (
                <li key={i} className="small">{l.text} <span className="row" style={{ display: "inline-flex", gap: 6, flexWrap: "wrap" }}>{l.citations.slice(0, 3).map(cite)}{l.citations.length > 3 && <span className="xs muted">+{l.citations.length - 3} more</span>}</span></li>
              ))}
            </ul>
            <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", alignItems: "start" }}>
              <table aria-label="Anchor book by investor category">
                <thead><tr><th>Category</th><th className="r">Investors</th><th className="r">Share of book</th></tr></thead>
                <tbody>{d.categories.map((c) => <tr key={c.category}><td>{c.label}</td><td className="r num">{c.rows}</td><td className="r num">{c.pct}%</td></tr>)}</tbody>
                {d.total_anchor_shares && <tfoot><tr><td colSpan={3} className="xs muted">{n(d.total_anchor_shares)} anchor shares in all</td></tr></tfoot>}
              </table>
              {d.top_amc && (
                <table aria-label="Top-15 domestic asset managers in the book">
                  <thead><tr><th>Top-15 AMC (rank)</th><th className="r">Schemes</th><th className="r">Share</th></tr></thead>
                  <tbody>{d.top_amc.amcs.map((a) => <tr key={a.name}><td>{a.name} <span className="xs muted">#{a.rank}</span></td><td className="r num">{a.schemes}</td><td className="r num">{a.pct}%</td></tr>)}</tbody>
                  <tfoot><tr><td colSpan={3} className="xs muted">together {d.top_amc.pct}% of the anchor book</td></tr></tfoot>
                </table>
              )}
              {d.global_allocators && d.global_allocators.matches.length > 0 && (
                <table aria-label="Large global allocators in the book">
                  <thead><tr><th>Global allocator (list rank)</th><th className="r">Share</th></tr></thead>
                  <tbody>{d.global_allocators.matches.map((g) => <tr key={g.name}><td>{g.name} <span className="xs muted">#{g.rank} {g.list.replace(/_/g, " ")}</span></td><td className="r num">{g.pct}%</td></tr>)}</tbody>
                  <tfoot><tr><td colSpan={2} className="xs muted">together {d.global_allocators.pct}% of the anchor book</td></tr></tfoot>
                </table>
              )}
            </div>
            {d.lockin && d.lockin.tranches.length > 0 && (
              <table aria-label="Anchor lock-in expiry">
                <thead><tr><th>Lock-in</th><th className="r">Shares</th><th className="r">Post-issue capital</th><th>Release date</th></tr></thead>
                <tbody>{d.lockin.tranches.map((t, i) => <tr key={i}><td>{t.pct_of_anchor}% of the anchor book, {t.days} days</td><td className="r num">{n(t.shares)}</td><td className="r num">{t.pct_post_issue}%</td><td className="num">{t.release_date}</td></tr>)}</tbody>
                <tfoot><tr><td colSpan={4} className="xs muted">from allotment on {d.lockin.allotment_date}{d.lockin.allotment_basis ? ` (${d.lockin.allotment_basis})` : ""}</td></tr></tfoot>
              </table>
            )}
          </>
        )}
      </div>
    </section>
  );
}
