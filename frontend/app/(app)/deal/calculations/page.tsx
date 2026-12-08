"use client";
import Link from "next/link";
import { Fragment, useState } from "react";
import { useRun } from "@/components/RunContext";
import { ErrorState, Loading } from "@/components/Shell";
import { periodLabel } from "@/lib/format";

const SECTIONS: [string, RegExp][] = [["Financial analysis", /@|cagr|stub/], ["Valuation", /^(mcap|issue_size|pe_|ps_|ev|pb_|peer|lot|offer_shares|ofs|fresh)/],
  ["Shareholding", /^(promoter|public|free_float)/], ["Anchor analysis", /^anchor|^net_offer|^qib/], ["Bank proposal & limits (SYNTHETIC)", /^(bank|industry|issuer_exposure|annual|cme)/]];

export default function Calculations() {
  const { run, loading, error } = useRun();
  const [open, setOpen] = useState<string | null>(null);
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const used = new Set<string>();
  return (
    <div className="stack">
      <h1>Calculations</h1>
      <p className="muted">Every metric is computed by the Decimal engine from cited inputs (no LLM arithmetic). Click a row for its formula, inputs and the unrounded result.</p>
      {SECTIONS.map(([title, rx]) => {
        const ms = run.metrics.filter((m: any) => !used.has(m.metric_id) && rx.test(m.metric_id));
        ms.forEach((m: any) => used.add(m.metric_id));
        if (!ms.length) return null;
        return (
          <div className="card" key={title} style={{ padding: 0 }}>
            <h2 style={{ padding: "14px 16px 0" }}>{title}</h2>
            <table>
              <thead><tr><th>Metric</th><th>Period</th><th className="num">Displayed</th><th>Status</th></tr></thead>
              <tbody>
                {ms.map((m: any) => (
                  <Fragment key={m.metric_id}>
                    <tr className={"clickable" + (open === m.metric_id ? " sel" : "")} onClick={() => setOpen(open === m.metric_id ? null : m.metric_id)} aria-expanded={open === m.metric_id}>
                      <td>{m.metric}</td><td className="small">{periodLabel(m.period)}</td><td className="num"><b>{m.display}</b></td>
                      <td><span className={`chip ${m.exception_status === "ok" ? "pass" : "cond"}`}>{m.exception_status}</span></td>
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
