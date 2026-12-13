// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import Link from "next/link";
import { fmtFact } from "@/lib/format";
import { useRun } from "./RunContext";
import { useSession } from "./Session";

const SHORT: Record<string, string> = { rhp: "RHP", rhp_copy: "RHP", prospectus: "Prospectus", abridged_prospectus: "Abridged",
  anchor_filing: "Anchor", exchange_notice: "Exchange", post_listing_disclosure: "BSE", basis_of_allotment_ad: "Allotment ad",
  price_band_ad: "Price band ad", nse_snapshot: "NSE", cme_summary: "CME", investment_policy: "Policy" };

/** "RHP p.12": the document type and page a value came from. */
export function srcLabel(run: any, f: any): string {
  const s = f?.source;
  if (!s?.file) return "—";
  const d = run.documents.find((x: any) => x.filename === s.file);
  return `${SHORT[d?.doc_type] || "Doc"} p.${s.page}`;
}

/** A page link that opens the value next to its page on the Evidence screen. */
export function PageLink({ fid, label }: { fid: string; label?: string }) {
  const { run, href } = useRun();
  const f = run?.facts?.[fid];
  if (!f?.source?.page) return null;
  return <Link className="src" href={href(`/evidence?f=${encodeURIComponent(fid)}`)}>{label || srcLabel(run, f)}</Link>;
}

/** A field's value in the chosen unit, or NOT FOUND (never a guess). */
export function useFact() {
  const { run } = useRun();
  const { unit } = useSession();
  return (fid: string) => {
    const f = run?.facts?.[fid];
    if (!f) return null;
    return { f, text: f.masked ? "•••" : fmtFact(f.value, f.unit, unit) };
  };
}

export function metricOf(run: any, id: string) { return run?.metrics?.find((m: any) => m.metric_id === id); }
