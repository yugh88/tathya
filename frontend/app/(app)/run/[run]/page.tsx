"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { timeSaved } from "@/components/Productivity";
import { useRun } from "@/components/RunContext";
import { useSession } from "@/components/Session";
import { Card, ErrorState, Loading, PageHead, Tile } from "@/components/ui";
import { useRegenerate } from "@/components/Workspace";
import { api } from "@/lib/api";
import { isCorrected, needsReview, policyStatus } from "@/lib/status";

type Next = { text: string; why: string; href?: string; action?: "regenerate" | "back" };

/** The one thing the signed-in role should do next on this run. */
function nextAction(role: string, user: string, run: any, n: { review: number; nf: number; corrected: number }): Next {
  const st = run.state;
  if (st.viewing_old) return { text: `Return to version ${st.current_version}`, why: `You are viewing version ${st.version}; actions apply to the current version.`, action: "back" };
  const openConflicts = run.exceptions.filter((e: any) => e.status === "open" && ["conflicting_values", "stale_market_data"].includes(e.type)).length;
  if (role === "analyst") {
    if (n.review) return { text: `Review ${n.review} field${n.review > 1 ? "s" : ""} marked MANUAL REVIEW`, why: "Accept each against its page, or correct it with a reason.", href: "/evidence?filter=review" };
    if (st.stale.outputs) return { text: `Regenerate the outputs at version ${st.version}`, why: "The calculations, policy checks or files were built from an earlier version.", action: "regenerate" };
    if (n.nf) return { text: `Look at ${n.nf} NOT FOUND field${n.nf > 1 ? "s" : ""}`, why: "Find them in the RHP, or ask the model on the public pages (the answer is queued for review).", href: "/evidence?filter=nf" };
    return { text: "Nothing is waiting for you", why: "Every field is verified or reviewed and the outputs are current." };
  }
  if (role === "reviewer") {
    if (openConflicts) return { text: `Resolve ${openConflicts} source conflict${openConflicts > 1 ? "s" : ""}`, why: "Choose the value and record a rationale; nothing is picked silently.", href: "/evidence?filter=review" };
    if (n.review) return { text: `Review ${n.review} field${n.review > 1 ? "s" : ""} marked MANUAL REVIEW`, why: "Accept or correct each one against its page.", href: "/evidence?filter=review" };
    const done = Object.values(run.review.section_status || {}).filter((s) => s === "reviewed").length;
    return { text: "Mark the IC note sections reviewed", why: `${done} section${done === 1 ? "" : "s"} marked reviewed so far.`, href: "/outputs#ic-note" };
  }
  if (role === "approver") {
    const maker = (st.makers || []).includes(user);
    if (st.approval) return st.stale.outputs ? { text: `Regenerate the IC note at version ${st.version}`, why: "Approved; the files still show an earlier version.", action: "regenerate" }
      : { text: "Download the approved outputs", why: `Version ${st.version} is approved and the files are stamped with it.`, href: "/outputs" };
    if (maker) return { text: "Another approver must approve this run", why: "You edited or reviewed this run, so you cannot also approve it (maker ≠ checker).", href: "/audit" };
    return { text: `Approve version ${st.version}`, why: n.corrected ? `${n.corrected} value${n.corrected > 1 ? "s" : ""} changed by a person await approval.` : "No person-made changes; approve the draft for IC circulation.", href: "/outputs#approval" };
  }
  return { text: "Verify the audit chain and export it", why: "Read-only: every action, version and output stamp is in the chain.", href: "/audit" };
}

export default function Overview() {
  const { run, loading, error, href, setView } = useRun();
  const { user } = useSession();
  const regen = useRegenerate();
  const [ev, setEv] = useState<any>(null);
  const [tm, setTm] = useState<any>(null);
  const [note, setNote] = useState<any>(null);
  const { q } = useRun();
  useEffect(() => {
    api("/api/metrics/eval").then(setEv).catch(() => setEv({}));
    api("/api/metrics/timing").then(setTm).catch(() => setTm({}));
  }, []);
  useEffect(() => { if (run) api(q("/api/note")).then(setNote).catch(() => setNote({})); }, [run?.state?.version, run?.run_id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const facts = Object.values(run.facts) as any[];
  const found = facts.filter((f) => f.value !== null && f.value !== undefined);
  const n = { review: facts.filter(needsReview).length, nf: facts.length - found.length, corrected: facts.filter(isCorrected).length };
  const cited = found.filter((f) => f.source?.page && f.source?.snippet).length;
  const st = run.state;
  const tests = run.policy.tests as any[];
  const count = (s: string) => tests.filter((t) => policyStatus(t, st.stale.rules) === s).length;
  const isRef = ev?.deal && ev.deal === run.config?.deal?.id;
  const ts = ev?.productivity && tm ? timeSaved(ev, tm) : null;
  const nx = nextAction(user!.role, user!.user, run, n);
  return (
    <div className="stack">
      <PageHead title="Overview" purpose="A short summary of this run. Every number links to the evidence behind it." />
      <Card title={run.facts?.company_name?.value || run.config.deal.issuer}
        purpose={<>Run <span className="tabular">{run.run_id}</span> · version {st.version}{st.approval ? ` · approved by ${st.approval.by}` : " · not approved"} · {run.config.deal.board === "sme" ? "SME" : "Mainboard"} · as-of {run.config.deal.as_of}</>}>
        <p className="coverage" data-testid="coverage">
          <Link href={href("/evidence")}><b className="tabular">{found.length} of {facts.length}</b> found</Link> ·{" "}
          <Link href={href("/evidence?filter=review")}><b className="tabular">{n.review}</b> to review</Link> ·{" "}
          <Link href={href("/evidence?filter=nf")}><b className="tabular">{n.nf}</b> NOT FOUND</Link>
        </p>
      </Card>

      <section aria-labelledby="sc-h" className="stack">
        <h2 id="sc-h" className="tt">Scorecard</h2>
        <div className="tiles">
          <Tile href={href("/audit#evaluation")} label="Accuracy" value={isRef ? `${(ev.extraction.accuracy * 100).toFixed(1)}%` : "Not measured"}
            sub={isRef ? `${ev.extraction.correct}/${ev.extraction.n} gold-labelled fields · critical ${ev.extraction.critical_correct}/${ev.extraction.critical_n}` : "no gold labels for this RHP"} />
          <Tile href={href("/evidence")} label="Citations" value={found.length ? `${Math.round((cited / found.length) * 100)}%` : "–"}
            sub={`${cited}/${found.length} values with page and verbatim quote`} />
          <Tile href={href("/policy")} label="Policy tests" value={`${count("PASS")} PASS`}
            sub={`${count("CONDITIONAL")} CONDITIONAL · ${count("MANUAL REVIEW")} MANUAL REVIEW · ${count("FAIL")} FAIL · conclusion ${run.policy.blocked ? "BLOCKED" : run.policy.conclusion}`}
            status={st.stale.policy ? "STALE" : run.policy.blocked ? "BLOCKED" : undefined} />
          <Tile href={href("/outputs#ic-note")} label="Completeness" value={note?.completeness ? `${note.completeness.item_populated_pct}%` : "…"}
            sub={note?.completeness ? `IC note: ${note.completeness.items_populated}/${note.completeness.items_total} items, ${note.completeness.sections_populated}/${note.completeness.sections_system} sections populated` : "IC note items populated"}
            status={st.stale.outputs ? "STALE" : undefined} />
          <Tile href={href("/audit#productivity")} label="Time saved" value={ts ? `${Math.round(ts.reduction * 100)}%` : "…"}
            sub={ts ? `first draft ${ts.manual.toFixed(1)} h by hand → ${ts.tathya.toFixed(2)} h with TATHYA · ${ts.measured ? "team time study on the reference deal" : "assumed"}` : "time to first draft"} />
        </div>
      </section>

      <Card title="Next for you" purpose={`Signed in as ${user!.role}. One action at a time; the guided path is under Start here.`} tone="warn"
        actions={nx.action === "regenerate" ? <button className="primary" onClick={regen.go} disabled={regen.busy || !regen.can}>{regen.busy ? "Regenerating…" : "Regenerate"}</button>
          : nx.action === "back" ? <button className="primary" onClick={() => setView(null)}>Back to current</button>
          : nx.href ? <Link className="btn primary" href={href(nx.href)}>Go</Link> : undefined}>
        <p data-testid="next-action"><b>{nx.text}</b></p>
        <p className="small muted">{nx.why}</p>
      </Card>
      <p className="small"><Link href={href("/start")}>New here? Follow the six steps under Start here →</Link></p>
    </div>
  );
}
