"use client";
import Link from "next/link";
import { Fragment, useState } from "react";
import { useRun } from "@/components/RunContext";
import { Banner, Card, ErrorState, Loading, PageHead, ShowMore, StatusChip } from "@/components/ui";
import { StalePrompt } from "@/components/Workspace";
import { policyStatus } from "@/lib/status";

const isMonitoring = (t: any) => /monitoring/i.test(t.rule);

export default function Policy() {
  const { run, loading, error, href } = useRun();
  const [open, setOpen] = useState<string | null>(null);
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const p = run.policy;
  const stale: string[] = run.state.stale.rules;
  const target = (id: string) => run.metrics.some((m: any) => m.metric_id === id) ? href(`/calculations?m=${encodeURIComponent(id)}`)
    : run.facts[id] ? href(`/evidence?f=${encodeURIComponent(id)}`) : null;
  return (
    <div className="stack">
      <PageHead title="Policy Checks" purpose={`Policy ${p.version} (${p.status}). Uncertain inputs turn PASS into MANUAL REVIEW; an unapproved policy withholds the conclusion. The recommendation stays with the Investment Committee.`} />
      <StalePrompt kind="policy" />
      {p.blocked && (
        <Banner kind="blocked"><b>BLOCKED</b> The automated conclusion is withheld: {p.block_reasons.join(" · ")}</Banner>
      )}
      <Card title="Checks" purpose={`${p.tests.length} checks: the seven mandatory rules, then the issuer, annual-IPO and CME limits.`} flush>
        <table>
          <thead><tr><th>Rule</th><th>Threshold</th><th>Actual</th><th>Status</th></tr></thead>
          <tbody>
            <ShowMore items={p.tests} cols={4} label="more checks" render={(t: any) => {
              const u = t.utilisation ? Number(t.utilisation) * 100 : null;
              const links = Object.keys(t.inputs || {}).filter((k) => !k.startsWith("_")).map((k) => [k, target(k)] as const);
              return (
                <Fragment key={t.rule_id}>
                  <tr className={"clickable" + (open === t.rule_id ? " sel" : "")} onClick={() => setOpen(open === t.rule_id ? null : t.rule_id)} id={t.rule_id}>
                    <td><button className="linkish" aria-expanded={open === t.rule_id} onClick={(e) => { e.stopPropagation(); setOpen(open === t.rule_id ? null : t.rule_id); }}>
                      <span className="muted tabular">{t.rule_id.split("_")[0]}</span> {t.rule}</button>
                      {t.synthetic_inputs && <span className="badge-syn" style={{ marginLeft: 6 }}>SYNTHETIC</span>}</td>
                    <td className="small tabular">{t.threshold}</td>
                    <td className="small tabular">{t.actual}</td>
                    <td><StatusChip s={policyStatus(t, stale)} tag={isMonitoring(t) ? "monitoring rule" : undefined} /></td>
                  </tr>
                  {open === t.rule_id && (
                    <tr className="detail-row"><td colSpan={4}>
                      <div className="stack small">
                        <p>{t.reason}</p>
                        {u !== null && (
                          <div>
                            <div className="row"><span className="tabular">Utilisation {u.toFixed(1)}%</span><span className="right muted tabular">headroom ₹{(Number(t.headroom) / 1e7).toLocaleString("en-IN", { maximumFractionDigits: 2 })} cr</span></div>
                            <div className="bar" role="meter" aria-valuenow={u} aria-valuemin={0} aria-valuemax={100} aria-label={`${t.rule_id} utilisation`}>
                              <i style={{ width: `${Math.min(100, u)}%`, background: u > 100 ? "var(--fail)" : u > 90 ? "var(--await)" : "var(--pass)" }} />
                            </div>
                          </div>
                        )}
                        <div className="muted">Clause: {t.policy_clause}</div>
                        {links.length > 0 && <div className="row wrap"><span className="muted">Inputs:</span>{links.map(([k, h]) => h ? <Link key={k} href={h} className="chip">{k.replace(/_/g, " ")} →</Link> : <span key={k} className="chip">{k.replace(/_/g, " ")}</span>)}</div>}
                      </div>
                    </td></tr>
                  )}
                </Fragment>
              );
            }} />
          </tbody>
        </table>
      </Card>
    </div>
  );
}
