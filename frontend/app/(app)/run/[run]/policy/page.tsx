// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import Link from "next/link";
import { useState } from "react";
import { Field, Modal } from "@/components/Modal";
import { useRun } from "@/components/RunContext";
import { useSession } from "@/components/Session";
import { Status } from "@/components/Status";
import { ErrorState, Loading, PageHead } from "@/components/ui";
import { useRegenerate } from "@/components/Workspace";
import { policyStatus } from "@/lib/status";
import { useAction, useActions } from "@/lib/store";

const LIMIT_RULES = ["L1_ISSUER_LIMIT", "L2_ANNUAL_IPO_LIMIT", "L3_CME_LIMIT", "R6_GROUP_CONC"];
const MANDATORY = (id: string) => /^R\d/.test(id);

function usedLimit(t: any) {
  const m = /(₹[\d,.]+ cr) of (₹[\d,.]+ cr)/.exec(t.actual || "");
  if (m) return `${m[1]} / ${m[2]}`;
  const lim = /(₹[\d,.]+ cr)/.exec(t.threshold || "");
  return lim ? `${t.actual} / ${lim[1]}` : t.actual;
}
const cr = (inr: string) => `₹${(Number(inr) / 1e7).toLocaleString("en-IN", { maximumFractionDigits: 2, minimumFractionDigits: 2 })} cr`;

export default function Policy() {
  const { run, runId, view, error, href } = useRun();
  const { user, toast } = useSession();
  const regen = useRegenerate();
  const acts = useActions(runId);
  const [note, setNote] = useState<any>(null);
  const [text, setText] = useState("");
  const add = useAction(runId, () => { toast("Reviewer note added"); setNote(null); setText(""); }, (m) => toast(m));
  if (error) return <ErrorState msg={error} />;
  if (!run) return <Loading rows={9} />;
  const P = run.policy;
  const stale: string[] = run.state.stale.rules;
  const tests = P.tests as any[];
  const mand = tests.filter((t) => MANDATORY(t.rule_id));
  const limits = tests.filter((t) => LIMIT_RULES.includes(t.rule_id));
  const notes = (id: string) => ((acts.data || []) as any[]).filter((a) => a.kind === "comment" && a.subject === id);
  const counts = (["PASS", "CONDITIONAL", "MANUAL REVIEW", "BLOCKED", "FAIL", "STALE"] as const)
    .map((s) => [s, mand.filter((t) => policyStatus(t, stale) === s).length] as const).filter(([, n]) => n);
  const uncertain = P.blocked || tests.some((t) => ["MANUAL_REVIEW", "BLOCKED"].includes(t.status));
  const synthetic = tests.some((t) => t.synthetic_inputs) || run.config?.cme?.synthetic_file;
  const masked = run.masked;
  const exFor = (t: any) => (run.exceptions as any[]).find((e) => e.status === "open" && Object.keys(t.inputs || {}).some((k) => e.subject === k || e.subject === t.rule_id));
  const canNote = user!.role !== "auditor" && !view;
  return (
    <div className="page">
      <PageHead title="Policy checks" purpose="Rules come from the Investment Policy with exact clause references. The system reports; it never concludes when inputs are uncertain.">
        <span className="tag" data-testid="policy-tag">POLICY {String(P.version).toUpperCase()}{synthetic ? " · SYNTHETIC LIMITS" : ""}</span>
        <button className="btn" onClick={regen.go} disabled={regen.busy || !regen.can} title="Recompute calculations and policy checks for the current version">{regen.busy ? "Re-running…" : "Re-run checks"}</button>
      </PageHead>
      {uncertain && (
        <div className="banner blocked" role="status" data-testid="no-conclusion">
          <span className="chip blk">NO AUTOMATED CONCLUSION</span>
          <span>{(P.block_reasons as string[]).map((r) => r.replace(/\.?$/, ".")).join(" ")}{!P.block_reasons?.length && "One or more checks need a person."} Status updates when these close.</span>
        </div>
      )}
      {stale.length > 0 && !view && <div className="banner warn"><span className="chip cond">STALE</span><span>{stale.length} check{stale.length > 1 ? "s" : ""} read a value changed since version {run.state.derived_version}. Re-run to update them.</span></div>}
      {P.status === "placeholder" && <div className="banner info"><span>The bank&apos;s Investment Policy extract has not been received: thresholds are a placeholder (v0) and clause references read PENDING. The rules and thresholds are configured in <code>config/policies</code> and are replaced, not edited here, when the extract arrives.</span></div>}

      <section className="card" aria-labelledby="mand-h">
        <div className="card-h"><h2 id="mand-h">Mandatory checks</h2><span className="sub">{counts.map(([s, n]) => `${n} ${s.toLowerCase()}`).join(" · ")}</span></div>
        <table data-testid="policy">
          <thead><tr><th className="r">#</th><th>Rule</th><th>Clause</th><th>Threshold</th><th>Actual</th><th>Status</th><th>Reviewer note</th></tr></thead>
          <tbody>
            {mand.map((t) => {
              const n = tests.indexOf(t) + 1, ex = exFor(t), ns = notes(t.rule_id);
              return (
                <tr key={t.rule_id}>
                  <td className="r num">{n}</td>
                  <td>{t.rule}<div className="xs muted">{t.reason}</div></td>
                  <td className="small">{/PENDING/.test(t.policy_clause) ? <span className="muted">PENDING</span> : t.policy_clause}</td>
                  <td className="num">{t.threshold}</td>
                  <td className="num">{t.masked ? "•••" : t.actual}{ex && <> <Link href={href(`/exceptions?e=${ex.exc_id}`)} title={ex.message}>*</Link></>}</td>
                  <td><Status s={policyStatus(t, stale)} tag={stale.includes(t.rule_id) ? undefined : t.status === "CONDITIONAL" && /monitor/i.test(t.rule) ? "monitoring rule" : undefined} /></td>
                  <td className="small">{t.reviewer_note || (ns.length ? <>{ns[ns.length - 1].after} <span className="muted">· {ns[ns.length - 1].user}</span></> : null)}
                    {canNote && <div><button className="linkish xs" onClick={() => setNote(t)}>{ns.length || t.reviewer_note ? "Add another note" : "Add note"}</button></div>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {mand.some((t) => exFor(t)) && <div className="card-f">* value under an open exception; the check stays MANUAL REVIEW until it closes.</div>}
      </section>

      <section className="card" aria-labelledby="lim-h">
        <div className="card-h"><h2 id="lim-h">Limits, utilisation and headroom</h2><span className="sub">from the {synthetic ? "SYNTHETIC " : ""}CME summary, including this proposed bid</span></div>
        {masked && limits.every((t) => t.masked) ? (
          <div className="empty"><b>Restricted.</b>Limits and exposures come from the Investment Policy and CME summary, which your role does not see. Visible to: {masked.visible_to.join(", ")}.</div>
        ) : (
          <table data-testid="limits">
            <thead><tr><th>Limit</th><th className="r">Used / limit</th><th style={{ width: "28%" }}>Utilisation</th><th className="r">Headroom</th><th>Status</th></tr></thead>
            <tbody>
              {limits.map((t) => {
                const u = Number(t.utilisation);
                const tone = !Number.isFinite(u) ? "var(--faint)" : u >= 0.9 ? "var(--fail)" : u >= 0.75 ? "#C2883A" : "var(--accent)";
                return (
                  <tr key={t.rule_id}>
                    <td>{t.rule}</td>
                    <td className="r num">{t.masked ? "•••" : usedLimit(t)}</td>
                    <td>{Number.isFinite(u) && !t.masked ? <div className="bar" role="img" aria-label={`${Math.round(u * 100)}% used`}><span style={{ width: `${Math.min(100, u * 100)}%`, background: tone, display: "block", height: "100%" }} /></div> : "—"}</td>
                    <td className="r num">{t.masked || t.headroom == null ? "—" : `${cr(t.headroom)} · ${Math.round((1 - u) * 100)}%`}</td>
                    <td><Status s={policyStatus(t, stale)} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>
      {note && (
        <Modal title={`Reviewer note: ${note.rule}`} onClose={() => setNote(null)}
          footer={<><button className="btn" onClick={() => setNote(null)}>Cancel</button><button className="btn primary" disabled={text.trim().length < 2 || add.isPending}
            onClick={() => add.mutate({ kind: "comment", subject: note.rule_id, text: text.trim() })}>Save note</button></>}>
          <p className="small muted">A note is recorded in the audit log with your name; it does not change the check&apos;s status.</p>
          <Field label="Note"><textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} /></Field>
        </Modal>
      )}
    </div>
  );
}
