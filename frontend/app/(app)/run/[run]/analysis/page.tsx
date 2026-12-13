"use client";
import Link from "next/link";
import { Fragment, useEffect, useState } from "react";
import { useRun } from "@/components/RunContext";
import { Card, Details, ErrorState, Loading, PageHead, ShowMore, StatusChip } from "@/components/ui";
import { StalePrompt } from "@/components/Workspace";
import { periodLabel } from "@/lib/format";
import { metricStatus } from "@/lib/status";

const SECTIONS: [string, string, RegExp][] = [
  ["Financial analysis", "Growth, margins and returns from the restated statements.", /@|cagr|stub/],
  ["Valuation", "Market capitalisation, issue size and multiples at the floor and cap of the price band.", /^(mcap|issue_size|pe_|ps_|ev|pb_|peer|lot|offer_shares|ofs|fresh)/],
  ["Shareholding", "Promoter, public and free-float holdings before and after the offer.", /^(promoter|public|free_float)/],
  ["Anchor analysis", "Anchor book: allocation, mutual-fund share, reconciliation with the letter.", /^anchor|^net_offer|^qib/],
  ["Bank proposal and limits (SYNTHETIC)", "The bank's application against its exposure limits: synthetic test values.", /^(bank|industry|issuer_exposure|annual|cme)/],
];

export default function Calculations() {
  const { run, loading, error, href } = useRun();
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => { // ?m=metric opens that calculation (from a policy check or the IC note)
    const m = run && new URLSearchParams(window.location.search).get("m");
    if (m) { setOpen(m); setTimeout(() => document.getElementById("m-" + m)?.scrollIntoView({ block: "center" }), 60); }
  }, [run]);
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const stale: string[] = run.state.stale.metrics;
  const used = new Set<string>();
  const groups = SECTIONS.map(([t, p, rx]) => {
    const ms = run.metrics.filter((m: any) => !used.has(m.metric_id) && rx.test(m.metric_id));
    ms.forEach((m: any) => used.add(m.metric_id));
    return [t, p, ms] as const;
  });
  const rest = run.metrics.filter((m: any) => !used.has(m.metric_id));
  if (rest.length) groups.push(["Other", "Calculations not in a group above.", rest]);
  return (
    <div className="stack">
      <PageHead title="Calculations" purpose={`${run.metrics.length} metrics computed by the Decimal engine from cited inputs (no model arithmetic). Open a row for its formula, inputs and unrounded result.`} />
      <StalePrompt kind="calculations" />
      {groups.filter(([, , ms]) => ms.length).map(([title, purpose, ms]) => (
        <Card key={title} title={title} purpose={purpose} flush>
          <table>
            <thead><tr><th>Metric</th><th>Period</th><th className="num">Value</th><th>Status</th></tr></thead>
            <tbody>
              <ShowMore items={ms as any[]} cols={4} label="more calculations" render={(m: any) => (
                <Fragment key={m.metric_id}>
                  <tr id={"m-" + m.metric_id} className={"clickable" + (open === m.metric_id ? " sel" : "")} onClick={() => setOpen(open === m.metric_id ? null : m.metric_id)}>
                    <td><button className="linkish" aria-expanded={open === m.metric_id} onClick={(e) => { e.stopPropagation(); setOpen(open === m.metric_id ? null : m.metric_id); }}>{m.metric}</button></td>
                    <td className="small">{periodLabel(m.period)}</td>
                    <td className="num tabular">{m.display}</td>
                    <td><StatusChip s={metricStatus(m, stale)} tag={m.exception_status !== "ok" ? m.exception_status.replace(/_/g, " ") : undefined} /></td>
                  </tr>
                  {open === m.metric_id && (
                    <tr className="detail-row"><td colSpan={4}>
                      <div className="stack small">
                        <div><b>Formula</b>: {m.formula}</div>
                        <div><b>Unrounded result</b>: <span className="tabular">{m.result ?? "n/m"}</span> {m.unit} · shown as {m.display}</div>
                        {m.note && <div className="muted">{m.note}</div>}
                        <table><thead><tr><th>Input</th><th className="num">Value</th><th>Source</th></tr></thead><tbody>
                          {m.inputs.map((i: any, k: number) => (
                            <tr key={k}><td>{i.name}</td><td className="num tabular">{i.value}</td>
                              <td>{i.source ? <Link href={href(`/evidence?f=${encodeURIComponent(i.field_id || "")}`)}>{i.source.file} p.{i.source.page}</Link>
                                : i.field_id && run.metrics.some((x: any) => x.metric_id === i.field_id) ? <button className="linkish" onClick={() => setOpen(i.field_id)}>calculation: {i.field_id}</button>
                                : <span className="muted">{i.field_id ? (run.facts[i.field_id] ? <Link href={href(`/evidence?f=${encodeURIComponent(i.field_id)}`)}>{i.field_id}</Link> : "computed") : "parameter"}</span>}</td></tr>
                          ))}
                        </tbody></table>
                      </div>
                    </td></tr>
                  )}
                </Fragment>
              )} />
            </tbody>
          </table>
        </Card>
      ))}
      <Details summary={`Details: checks against figures the issuer printed (${run.cross_checks.length})`}>
        <table>
          <thead><tr><th>Metric</th><th className="num">TATHYA computed</th><th className="num">Printed</th><th>Source</th><th>Result</th></tr></thead>
          <tbody>{run.cross_checks.map((c: any) => (
            <tr key={c.metric}><td>{c.metric}</td><td className="num tabular">{c.computed}</td><td className="num tabular">{c.certified}</td><td className="small">{c.source}</td>
              <td><StatusChip s={c.match ? "PASS" : "MANUAL REVIEW"} tag={c.match ? "match" : "mismatch"} /></td></tr>
          ))}</tbody>
        </table>
      </Details>
    </div>
  );
}
