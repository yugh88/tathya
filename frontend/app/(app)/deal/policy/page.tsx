"use client";
import Link from "next/link";
import { inputTarget } from "@/components/nav";
import { useRun } from "@/components/RunContext";
import { ErrorState, Loading, PageHead } from "@/components/Shell";
import { STATUS_TONE } from "@/lib/format";

const LABEL: Record<string, string> = { PASS: "Pass", FAIL: "Fail", CONDITIONAL: "Conditional", MANUAL_REVIEW: "Manual review" };
// the label states the engine's own status; a monitoring rule (e.g. stop-loss) is shown as such, never as pass/fail
const isMonitoring = (t: any) => /monitoring/i.test(t.rule);

export default function Policy() {
  const { run, loading, error } = useRun();
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const p = run.policy;
  return (
    <div className="stack">
      <PageHead eyebrow="Analysis · investment policy checks" title="Policy compliance"
        lede="Seven mandatory checks plus issuer, annual-IPO and CME limits. Uncertain inputs downgrade PASS to manual review; an unapproved policy blocks the conclusion. The recommendation stays with the Investment Committee.">
        <span className="chip manual right">Policy {p.version} · {p.status}</span>
      </PageHead>
      <div className="grid g4">
        {p.tests.map((t: any) => {
          const u = t.utilisation ? Number(t.utilisation) * 100 : null;
          const links = Object.keys(t.inputs || {}).filter((k) => !k.startsWith("_")).map((k) => [k, inputTarget(k, run)] as const).filter(([, h]) => h);
          return (
            <article key={t.rule_id} className="card tile stack" aria-labelledby={"r-" + t.rule_id} style={{ padding: 18 }}>
              <div className="row">
                <span className="small muted tabular">{t.rule_id.split("_")[0]}</span>
                {t.synthetic_inputs && <span className="badge-syn">SYNTHETIC</span>}
                <span className={`chip ${isMonitoring(t) ? "ai" : STATUS_TONE[t.status]} right`}>{isMonitoring(t) ? `Monitoring · ${(LABEL[t.status] || t.status).toLowerCase()}` : LABEL[t.status] || t.status}</span>
              </div>
              <h3 id={"r-" + t.rule_id} style={{ margin: "8px 0 0" }}>{t.rule}</h3>
              <div className="grid g2 small" style={{ gap: 8 }}>
                <div><div className="muted">Threshold</div><b className="tabular">{t.threshold}</b></div>
                <div><div className="muted">Actual</div><b className="tabular">{t.actual}</b></div>
              </div>
              {u !== null && (
                <div>
                  <div className="row small"><span className="tabular">Utilisation {u.toFixed(1)}%</span><span className="right muted tabular">headroom ₹{(Number(t.headroom) / 1e7).toLocaleString("en-IN", { maximumFractionDigits: 2 })} cr</span></div>
                  <div className="bar" role="meter" aria-valuenow={u} aria-valuemin={0} aria-valuemax={100} aria-label={`${t.rule_id} utilisation`}>
                    <i style={{ width: `${Math.min(100, u)}%`, background: u > 100 ? "var(--fail)" : u > 90 ? "var(--await)" : "var(--pass)" }} />
                  </div>
                </div>
              )}
              <p className="small muted">{t.reason}</p>
              <div className="small muted">Clause: {t.policy_clause}</div>
              {links.length > 0 && (
                <div className="row wrap small" style={{ gap: 6 }}>
                  <span className="muted">Inputs:</span>
                  {links.map(([k, h]) => <Link key={k} href={h!} className="chip">{k.replace(/_/g, " ")} →</Link>)}
                </div>
              )}
            </article>
          );
        })}
      </div>
    </div>
  );
}
