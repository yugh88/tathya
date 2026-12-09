"use client";
import Link from "next/link";
import { Fragment, useEffect } from "react";
import { useDraft, useRun } from "@/components/RunContext";
import { ErrorState, Loading, PageHead } from "@/components/Shell";
import { periodLabel } from "@/lib/format";

const SECTIONS: [string, RegExp][] = [["Financial analysis", /@|cagr|stub/], ["Valuation", /^(mcap|issue_size|pe_|ps_|ev|pb_|peer|lot|offer_shares|ofs|fresh)/],
  ["Shareholding", /^(promoter|public|free_float)/], ["Anchor analysis", /^anchor|^net_offer|^qib/], ["Bank proposal & limits (SYNTHETIC)", /^(bank|industry|issuer_exposure|annual|cme)/]];

export default function Calculations() {
  const { run, loading, error } = useRun();
  const [open, setOpen] = useDraft<string | null>("calc.open", null);
  useEffect(() => { // ?m=metric opens that metric (from a policy card or an exception)
    const m = run && new URLSearchParams(window.location.search).get("m");
    if (m) { setOpen(m); setTimeout(() => document.getElementById("m-" + m)?.scrollIntoView({ block: "center" }), 60); }
  }, [run]); // eslint-disable-line react-hooks/exhaustive-deps
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const used = new Set<string>();
  return (
    <div className="stack">
      <PageHead eyebrow="Analysis" title="Calculations" lede="Every metric is computed by the Decimal engine from cited inputs (no LLM arithmetic). Open a row for its formula, inputs and the unrounded result; each input links to its source page." />
      {SECTIONS.map(([title, rx]) => {
        const ms = run.metrics.filter((m: any) => !used.has(m.metric_id) && rx.test(m.metric_id));
        ms.forEach((m: any) => used.add(m.metric_id));
        if (!ms.length) return null;
        return (
          <div className="card flush" key={title}>
            <h2>{title}</h2>
            <table>
              <thead><tr><th>Metric</th><th>Period</th><th className="num">Displayed</th><th>Status</th></tr></thead>
              <tbody>
                {ms.map((m: any) => (
                  <Fragment key={m.metric_id}>
                    <tr id={"m-" + m.metric_id} style={{ scrollMarginTop: 200 }} className={"clickable" + (open === m.metric_id ? " sel" : "")} onClick={() => setOpen(open === m.metric_id ? null : m.metric_id)}>
                      <td><button className="linkish" aria-expanded={open === m.metric_id} onClick={(e) => { e.stopPropagation(); setOpen(open === m.metric_id ? null : m.metric_id); }}>{m.metric}</button></td><td className="small">{periodLabel(m.period)}</td><td className="num"><b>{m.display}</b></td>
                      <td><span className={`chip ${m.exception_status === "ok" ? "pass" : "cond"}`}>{m.exception_status === "ok" ? "Pass" : m.exception_status.replace(/_/g, " ")}</span></td>
                    </tr>
                    {open === m.metric_id && (
                      <tr><td colSpan={4}>
                        <div className="stack small">
                          <div><b>Formula</b>: {m.formula}</div>
                          <div><b>Unrounded result</b>: <span className="tabular">{m.result ?? "n/m"}</span> {m.unit} · displayed {m.display}</div>
                          {m.note && <div className="muted">{m.note}</div>}
                          <table><thead><tr><th>Input</th><th className="num">Value</th><th>Source</th></tr></thead><tbody>
                            {m.inputs.map((i: any, k: number) => (
                              <tr key={k}><td>{i.name}</td><td className="num tabular">{i.value}</td>
                                <td>{i.source ? <Link href={`/deal/evidence?f=${encodeURIComponent(i.field_id || "")}`}>{i.source.file} p.{i.source.page}</Link> : <span className="muted">{i.field_id ? "computed" : "parameter"}</span>}</td></tr>
                            ))}
                          </tbody></table>
                        </div>
                      </td></tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        );
      })}
    </div>
  );
}
