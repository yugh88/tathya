"use client";
import { useRun } from "@/components/RunContext";
import { ErrorState, Loading } from "@/components/Shell";
import { STATUS_TONE } from "@/lib/format";

export default function Policy() {
  const { run, loading, error } = useRun();
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const p = run.policy;
  return (
    <div className="stack">
      <div className="row"><h1>Policy compliance</h1><span className="chip manual">{p.version} · {p.status}</span></div>
      <p className="muted">Seven mandatory checks plus issuer, annual-IPO and CME limits. Uncertain inputs downgrade PASS to MANUAL REVIEW; an unapproved policy blocks the conclusion. Recommendation stays with the Investment Committee.</p>
      <div className="grid g2">
        {p.tests.map((t: any) => {
          const u = t.utilisation ? Number(t.utilisation) * 100 : null;
          return (
            <div key={t.rule_id} className="card stack">
              <div className="row"><span className={`chip solid ${STATUS_TONE[t.status]}`}>{t.status.replace("_", " ")}</span><b>{t.rule_id}</b>{t.synthetic_inputs && <span className="badge-syn right">SYNTHETIC</span>}</div>
              <h3>{t.rule}</h3>
              <div className="small muted">Clause: {t.policy_clause}</div>
              <div className="grid g2 small"><div><div className="muted">Threshold</div><b>{t.threshold}</b></div><div><div className="muted">Actual</div><b>{t.actual}</b></div></div>
              {u !== null && (
                <div>
                  <div className="row small"><span>Utilisation {u.toFixed(1)}%</span><span className="right muted">headroom ₹{(Number(t.headroom) / 1e7).toLocaleString("en-IN", { maximumFractionDigits: 2 })} cr</span></div>
                  <div className="bar" role="meter" aria-valuenow={u} aria-valuemin={0} aria-valuemax={100} aria-label="utilisation"><i style={{ width: `${Math.min(100, u)}%`, background: u > 100 ? "var(--fail)" : u > 90 ? "var(--cond)" : "var(--pass)" }} /></div>
                </div>
              )}
              <p className="small">{t.reason}</p>
            </div>
          );
        })}
      </div>
    </div>
  );
}
