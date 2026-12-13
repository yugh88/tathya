// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useRun } from "@/components/RunContext";
import { useSession } from "@/components/Session";
import { Card, ErrorState, Loading, PageHead } from "@/components/ui";

/** The guided path, in the order of the rubric. A step is done when the run's own state says so; the two "look"
 *  steps are ticked when this browser has opened them. */
export default function Start() {
  const { run, runId, loading, error, href } = useRun();
  const { user } = useSession();
  const [seen, setSeen] = useState<Record<string, boolean>>({});
  useEffect(() => { setSeen(JSON.parse(sessionStorage.getItem(`tathya.seen.${runId}`) || "{}")); }, [runId]);
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const st = run.state;
  const corrected = st.versions.some((v: any) => v.kind === "correct");
  const firstReview = (Object.values(run.facts) as any[]).find((f) => f.validation_status !== "verified" && f.value !== null) || (Object.values(run.facts) as any[])[0];
  const resolved = st.versions.some((v: any) => v.kind === "resolve");
  const steps = [
    { k: "evidence", title: "Check a value against its page", who: "anyone", what: "Open a field: the value sits beside the source page, zoomed to the quoted region, with its confidence and why.",
      href: href(`/evidence?f=${encodeURIComponent(firstReview.field_id)}`), done: !!seen.evidence, cta: "Open a field" },
    { k: "correct", title: "Correct a value, with a reason", who: "analyst", what: "The original is kept; the run moves to a new version and every calculation, policy check and note section that used it turns STALE.",
      href: href(`/evidence?f=${encodeURIComponent(firstReview.field_id)}`), done: corrected, cta: "Go to the field" },
    { k: "resolve", title: "Resolve an exception", who: "reviewer", what: "Pick a source by hierarchy rank or enter another value, give the rationale, and see what re-runs before you save.",
      href: href("/exceptions"), done: resolved, cta: "Open exceptions" },
    { k: "regenerate", title: "Regenerate and review the IC note", who: "reviewer", what: "Rebuild the stale sections; facts, calculations and the system narrative are marked differently; mark sections reviewed.",
      href: href("/outputs"), done: !st.stale.outputs && !!st.outputs_version, cta: "Go to outputs" },
    { k: "approve", title: "Approve the version for IC", who: "approver (not anyone who edited it)", what: `Approve version ${st.current_version}. The server refuses anyone who corrected, resolved, confirmed or reviewed this run.`,
      href: href("/audit"), done: !!st.approval && !st.viewing_old, cta: "Go to approval" },
    { k: "history", title: "Read the audit trail", who: "anyone", what: "Who changed what, from which page, before and after, and why; compare versions; the hash chain is checked on every load.",
      href: href("/audit"), done: !!seen.history, cta: "Open Review & audit" },
  ];
  const next = steps.findIndex((s) => !s.done);
  return (
    <div className="page">
      <PageHead title="Start here" purpose={`Six steps through one run, in the order the work happens. You are signed in as ${user?.role}; the role menu at the top right switches user. A new RHP starts from New appraisal.`} />
      <Card title="Guided path" purpose={next === -1 ? "All six steps are done for this run." : `Next: step ${next + 1}.`}>
        <ol className="steps">
          {steps.map((s, i) => (
            <li key={s.k} className={s.done ? "done" : i === next ? "next" : undefined} data-step={i + 1}>
              <span className="step-n" aria-hidden>{s.done ? "✓" : i + 1}</span>
              <span className="sr-only">Step {i + 1}{s.done ? ", done" : ""}.</span>
              <div className="step-b">
                <div className="row wrap"><b>{s.title}</b><span className="small muted">· {s.who}</span>{s.done && <span className="chip st pass mini">done</span>}</div>
                <p className="small muted">{s.what}</p>
              </div>
              <Link className={"btn" + (i === next ? " primary" : "")} href={s.href}>{s.cta}</Link>
            </li>
          ))}
        </ol>
      </Card>
    </div>
  );
}
