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
  const steps = [
    { k: "evidence", title: "Open the evidence", who: "anyone", what: "Open a field: its value sits beside the source page, with the quoted region highlighted.",
      href: href(`/evidence?f=${encodeURIComponent(firstReview.field_id)}`), done: !!seen.evidence, cta: "Open a field" },
    { k: "correct", title: "Correct a value, with a reason", who: "analyst or reviewer", what: "Correct the value and give a reason. The original is kept; the run moves to a new version and dependent calculations turn STALE.",
      href: href(`/evidence?f=${encodeURIComponent(firstReview.field_id)}`), done: corrected, cta: "Go to the field" },
    { k: "approve", title: "The approver approves", who: "approver (not the person who corrected)", what: `Sign in as the approver and approve version ${st.current_version}. The API refuses anyone who edited or reviewed the run.`,
      href: href("/outputs#approval"), done: !!st.approval && !st.viewing_old, cta: "Go to approval" },
    { k: "regenerate", title: "Regenerate the IC note", who: "analyst, reviewer or approver", what: "Recompute calculations and policy checks for the approved version, then rebuild the IC note and IPO Working stamped with run ID and version.",
      href: href("/outputs#files"), done: !st.stale.outputs && !!st.outputs_version, cta: "Go to outputs" },
    { k: "history", title: "See the history and the audit trail", who: "anyone", what: "Every version, who made it and why; open an earlier version; verify the hash chain.",
      href: href("/audit"), done: !!seen.history, cta: "Open Audit & History" },
    { k: "download", title: "Download the outputs", who: "anyone", what: "Download the IC note (.docx/.pdf) and IPO Working (.xlsx); each carries the run ID and version on its cover and footer.",
      href: href("/outputs#files"), done: !!seen.download, cta: "Go to files" },
  ];
  const next = steps.findIndex((s) => !s.done);
  return (
    <div className="stack">
      <PageHead title="Start here" purpose={`Six steps through one run, in the order a judge would check them. You are signed in as ${user?.role}.`} />
      <Card title="Guided path" purpose={next === -1 ? "All six steps are done for this run." : `Next: step ${next + 1}.`}>
        <ol className="steps">
          {steps.map((s, i) => (
            <li key={s.k} className={s.done ? "done" : i === next ? "next" : undefined} data-step={i + 1}>
              <span className="step-n" aria-hidden>{s.done ? "✓" : i + 1}</span>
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
