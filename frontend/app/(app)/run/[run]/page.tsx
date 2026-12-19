// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { metricOf, PageLink, useFact } from "@/components/Facts";
import { DealClock } from "@/components/DealClock";
import { timeSaved } from "@/components/Productivity";
import { shortDate } from "@/lib/format";
import { useRun } from "@/components/RunContext";
import { useSession } from "@/components/Session";
import { Progress, Severity, Status } from "@/components/Status";
import { ErrorState, Loading, PageHead } from "@/components/ui";
import { useRegenerate } from "@/components/Workspace";
import { api } from "@/lib/api";
import { useExceptions, useNote } from "@/lib/store";

const SEV_ORDER: Record<string, number> = { critical: 0, high: 1, medium: 2, low: 3 };
const ROLE_NAME: Record<string, string> = { analyst: "Analyst", reviewer: "Reviewer", approver: "Approver", auditor: "Auditor" };

type Next = { label: string; href?: string; regen?: boolean };

/** What each role is here to do, in one line, with the three numbers that matter to it (problem statement roles). */
const ROLE_JOB: Record<string, { tone: string; job: string }> = {
  analyst: { tone: "an", job: "Check what was read from the RHP and correct anything wrong. Every value shows its page." },
  reviewer: { tone: "rv", job: "Resolve conflicts and exceptions, then review the IC note section by section." },
  approver: { tone: "ap", job: "Approve this version for the IC. You cannot approve a version you edited (maker ≠ checker)." },
  auditor: { tone: "au", job: "Read-only. Every value, change and reason is versioned and hash-chained." },
};

/** The single primary action for the signed-in role on this run. */
function nextFor(role: string, user: string, s: any, open: any[]): Next {
  const crit = open.filter((e) => e.severity === "critical").length;
  if (s.viewing_old) return { label: `Back to v${s.current_version}` };
  if (role === "analyst") {
    if (s.stages.evidence.needs_review) return { label: `Review ${s.stages.evidence.needs_review} fields`, href: "/evidence?filter=review" };
    if (s.stale.metrics.length || !s.stages.outputs.done) return { label: `Regenerate at v${s.version}`, regen: true };
    return { label: "Open the outputs", href: "/outputs" };
  }
  if (role === "reviewer") {
    if (crit) return { label: `Resolve ${crit} critical item${crit > 1 ? "s" : ""}`, href: "/exceptions" };
    if (open.length) return { label: `Resolve ${open.length} open item${open.length > 1 ? "s" : ""}`, href: "/exceptions" };
    return { label: "Review the IC note", href: "/outputs" };
  }
  if (role === "approver") {
    if (s.approval) return { label: "Download the approved outputs", href: "/outputs" };
    if ((s.makers || []).includes(user)) return { label: "See who must approve", href: "/audit" };
    return { label: `Approve v${s.version} for IC`, href: "/audit" };
  }
  return { label: "Open the audit log", href: "/audit" };
}

export default function Overview() {
  const { run, summary: s, runId, view, href, error, setView } = useRun();
  const { user } = useSession();
  const exc = useExceptions(runId, view);
  const note = useNote(runId, view);
  const ev = useQuery({ queryKey: ["eval"], queryFn: () => api("/api/metrics/eval"), staleTime: 300_000 });
  const tm = useQuery({ queryKey: ["timing"], queryFn: () => api("/api/metrics/timing"), staleTime: 300_000 });
  const regen = useRegenerate();
  const fact = useFact();
  if (error) return <ErrorState msg={error} />;
  if (!run || !s) return <Loading rows={8} />;
  const st = s.stages;
  const open = ((exc.data?.items || []) as any[]).filter((e) => e.status === "open")
    .sort((a, b) => (SEV_ORDER[a.severity] ?? 9) - (SEV_ORDER[b.severity] ?? 9));
  const crit = open.filter((e) => e.severity === "critical").length;
  const nx = nextFor(user!.role, user!.user, s, open);
  const me = (role: string) => (user!.role === role ? `${ROLE_NAME[role]} (you)` : ROLE_NAME[role]);
  const role = user!.role;
  const roleStats: [string, React.ReactNode][] = role === "analyst"
    ? [["Fields to review", st.evidence.needs_review], ["Found", `${st.evidence.found} / ${st.evidence.count}`], ["Calculations", st.analysis.count]]
    : role === "reviewer"
    ? [["Open items", open.length], ["Critical", crit], ["Policy checks", st.policy.count]]
    : role === "approver"
    ? [["Version", `v${s.current_version}`], ["Conclusion", s.blocked ? "BLOCKED" : "ready"], ["Approval", s.approval ? `v${s.approval.version}` : "pending"]]
    : [["Versions", `v${s.current_version}`], ["Documents", st.documents.count], ["Approval", s.approval ? `v${s.approval.version}` : "pending"]];

  const rows: { n: number; name: string; path: string; status: React.ReactNode; items: React.ReactNode; owner: string; sel?: boolean }[] = [
    { n: 1, name: "Documents & snapshots", path: "/documents", status: <Progress p="COMPLETE" />, items: `${st.documents.count} files`, owner: "System" },
    { n: 2, name: "Evidence extraction", path: "/evidence",
      status: st.evidence.needs_review ? <Progress p="NEEDS REVIEW" /> : <Progress p="COMPLETE" />,
      items: `${st.evidence.found} / ${st.evidence.count} found${st.evidence.needs_review ? ` · ${st.evidence.needs_review} to review` : ""}`,
      owner: st.evidence.needs_review ? me("analyst") : "System" },
    { n: 3, name: "Exceptions", path: "/exceptions", status: st.exceptions.count ? <Progress p="NEEDS REVIEW" /> : <Progress p="COMPLETE" />,
      items: `${st.exceptions.count} open${st.exceptions.critical ? ` · ${st.exceptions.critical} critical` : ""}`, owner: me("reviewer") },
    { n: 4, name: "Analysis", path: "/analysis", status: st.analysis.stale ? <Status s="STALE" /> : <Progress p="COMPLETE" />,
      items: `${st.analysis.count} metrics${st.analysis.stale ? ` · ${st.analysis.stale} stale` : ""}`, owner: "System" },
    { n: 5, name: "Policy checks", path: "/policy", status: st.policy.stale ? <Status s="STALE" /> : s.blocked ? <Status s="BLOCKED" /> : <Progress p="COMPLETE" />,
      items: `${st.policy.count} checks`, owner: s.blocked && st.exceptions.count ? "Waits on stage 3" : "System" },
    { n: 6, name: "Outputs", path: "/outputs", status: st.outputs.count === 0 ? <Progress p="NOT STARTED" /> : !st.outputs.done ? <Status s="STALE" /> : <Progress p="COMPLETE" />,
      items: st.outputs.count ? `${st.outputs.count} files at v${st.outputs.version}` : "Working · IC note · 2 reports", owner: me("reviewer") },
    { n: 7, name: "Approval", path: "/audit", status: s.approval ? <Progress p="COMPLETE" /> : <Progress p="NOT STARTED" />,
      items: s.approval ? `v${s.approval.version} by ${s.approval.by}` : "Maker ≠ checker", owner: me("approver") },
  ];
  const current = rows.find((r) => !(r.status as any)?.props?.p || (r.status as any).props.p !== "COMPLETE");
  const firstOpen = current?.n;

  const glance: { k: string; v: React.ReactNode }[] = [];
  const pl = fact("price_band_low"), ph = fact("price_band_high");
  const nfChip = <Status s="NOT FOUND" />;
  const mv = (m: any) => (m.result == null ? <>{nfChip} <span className="xs muted">input missing</span></> : <span className="num">{m.display}</span>);
  if (pl?.f.value != null || ph?.f.value != null) glance.push({ k: "Price band", v: <>{pl?.text ?? "—"} – {ph?.text ?? "—"} <PageLink fid="price_band_high" /></> });
  else glance.push({ k: "Price band", v: nfChip });
  const iz = metricOf(run, "issue_size_high");
  if (iz) glance.push({ k: "Issue size (at upper band)", v: <>{mv(iz)} <Link className="src" href={href(`/analysis?m=${iz.metric_id}`)}>calc</Link></> });
  const fr = fact("fresh_issue_shares"), of = fact("ofs_shares");
  if (fr?.f.value == null && of?.f.value == null) glance.push({ k: "Fresh issue / OFS (shares)", v: nfChip });
  else if (fr || of) glance.push({ k: "Fresh issue / OFS (shares)", v: <>{fr?.f.value == null || Number(fr.f.value) === 0 ? "nil" : fr.text} / {of?.text ?? "—"} <PageLink fid="ofs_shares" /></> });
  const an = metricOf(run, "anchor_amount"), ar = metricOf(run, "anchor_investor_rows");
  if (an) glance.push({ k: "Anchor portion", v: <>{mv(an)}{ar && ar.result != null ? <> · {ar.display} investors</> : null} <PageLink fid="anchor_price" label="anchor" /></> });
  const bo = fact("bid_open_date"), bc = fact("bid_close_date");
  if (bo || bc) glance.push({ k: "Bidding", v: <>{shortDate(bo?.f.value) || "—"} – {shortDate(bc?.f.value) || "—"} <PageLink fid="bid_open_date" /></> });
  const rt = fact("issuer_rating");
  glance.push({ k: "Rating", v: rt?.f.value ? <>{rt.text} <PageLink fid="issuer_rating" /></> : <Status s="NOT FOUND" /> });

  const isRef = ev.data?.deal && ev.data.deal === run.config?.deal?.id;
  const comp = note.data?.completeness;
  const pol = run.policy.tests as any[];
  const ts = ev.data?.productivity && tm.data ? timeSaved(ev.data, tm.data) : null;
  const readiness: { k: string; v: React.ReactNode; sub?: string; to: string }[] = [
    { k: "Extraction", v: isRef ? `${(ev.data.extraction.accuracy * 100).toFixed(1)}%` : "—", sub: isRef ? "≥95 gold set" : "no gold set", to: "/audit#evaluation" },
    { k: "Calculations", v: `${run.metrics.length}`, sub: `${s.stale.metrics.length} stale`, to: "/analysis" },
    { k: "Facts cited", v: `${(Object.values(run.facts) as any[]).filter((f) => f.value != null && f.source?.snippet).length}/${st.evidence.found}`, to: "/evidence" },
    { k: "Policy tests", v: `${pol.length}/${pol.length}`, sub: "run", to: "/policy" },
    { k: "Note sections", v: comp ? `${comp.sections_populated}/${comp.sections_system}` : "…", sub: "drafted", to: "/outputs" },
    { k: "Draft time", v: !isRef ? "—" : ts ? `${ts.tathya.toFixed(1)} h` : "…", sub: !isRef ? "no time study on this run" : ts ? `vs ${ts.manual.toFixed(1)} h${ts.measured ? "" : " (assumed)"}` : undefined, to: "/audit#productivity" },
    { k: "Versions", v: `v${s.current_version}`, sub: s.approval ? "approved" : "not approved", to: "/audit" },
  ];

  const readyCard = (
      <section className="card" aria-labelledby="ready-h">
      <div className="card-h"><h2 id="ready-h">Evaluation readiness</h2><span className="sub">measured on this run</span></div>
      <div className="card-b" style={{ display: "grid", gridTemplateColumns: "repeat(7, minmax(0,1fr))", gap: 16 }}>
        {readiness.map((r) => (
          <Link key={r.k} href={href(r.to)} style={{ color: "var(--ink)" }}>
            <div className="k">{r.k}</div>
            <div className="num"><b>{r.v}</b>{r.sub && <span className="muted"> {r.sub}</span>}</div>
          </Link>
        ))}
      </div>
    </section>
  );

  return (
    <div className="page">
      <PageHead title="Overview" purpose="Where this appraisal stands.">
        <Link className="btn" href={href("/exceptions")}>Exception report</Link>
        {nx.regen ? <button className="btn primary" onClick={regen.go} disabled={regen.busy || !regen.can} data-testid="next-action">{regen.busy ? "Regenerating…" : nx.label}</button>
          : nx.href ? <Link className="btn primary" href={href(nx.href)} data-testid="next-action">{nx.label}</Link>
          : <button className="btn primary" onClick={() => setView(null)} data-testid="next-action">{nx.label}</button>}
      </PageHead>

      <section className={`role-card ${ROLE_JOB[role]?.tone || "au"}`} aria-label="Your role on this deal" data-testid="role-card">
        <div className="role-id">
          <span className="role-badge">{ROLE_NAME[role] || role}</span>
          <p className="role-job">{ROLE_JOB[role]?.job}</p>
        </div>
        <dl className="role-stats">
          {roleStats.map(([k, v]) => <div key={k}><dt>{k}</dt><dd className="num">{v}</dd></div>)}
        </dl>
      </section>

      {s.blocked && (
        <div className="banner blocked" role="status">
          <span className="chip blk">CONCLUSION BLOCKED</span>
          <span><b>{s.block_reasons.length} reason{s.block_reasons.length === 1 ? "" : "s"}:</b> {s.block_reasons[0]}{s.block_reasons.length > 1 ? ` (+${s.block_reasons.length - 1} more)` : ""}</span>
          <span className="act"><Link href={href("/policy")}>See why →</Link></span>
        </div>
      )}

      {role === "approver" && readyCard}

      <div className="grid" style={{ gridTemplateColumns: "minmax(0,1.9fr) minmax(0,1fr)", alignItems: "start" }}>
        <section className="card" aria-labelledby="prog-h">
          <div className="card-h"><h2 id="prog-h">Progress</h2><span className="sub">{role === "auditor" ? "7 stages" : "7 stages · yours highlighted"}</span></div>
          <table data-testid="progress">
            <thead><tr><th>Stage</th><th>Status</th><th className="r">Items</th><th>Owner</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.n} className={[r.n === firstOpen ? "sel" : "", r.owner.endsWith("(you)") ? "mine" : ""].join(" ").trim() || undefined}>
                  <td><Link href={href(r.path)} style={{ color: "var(--ink)", fontWeight: r.n === firstOpen ? 600 : 400 }}>{r.n} · {r.name}</Link></td>
                  <td>{r.status}</td><td className="r num">{r.items}</td><td className="muted">{r.owner}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <div className="stack">
          <DealClock runId={runId} />
          <section className="card" aria-labelledby="open-h">
            <div className="card-h"><h2 id="open-h">Open items</h2><span className="sub">by severity</span></div>
            {exc.isPending ? <div className="card-b"><div className="sk sk-line" /><div className="sk sk-line" /></div>
              : open.length === 0 ? <div className="empty"><b>Nothing open.</b>No exception is waiting for a person.</div>
              : (
                <table><thead className="sr-only"><tr><th>Severity</th><th>Item</th><th>Action</th></tr></thead><tbody>
                  {open.slice(0, 3).map((e) => (
                    <tr key={e.exc_id}>
                      <td style={{ width: 96 }}><Severity level={e.severity} /></td>
                      <td><span className="clamp2" title={e.message}>{e.message}</span></td>
                      <td className="r"><Link href={href(e.kind === "stale" ? "/documents#snapshots" : `/exceptions?e=${encodeURIComponent(e.exc_id)}`)}>{role === "auditor" ? "View" : e.kind === "stale" ? "Refresh" : "Resolve"}</Link></td>
                    </tr>
                  ))}
                </tbody></table>
              )}
            {open.length > 3 && <div className="card-f">+ {open.length - 3} more · <Link href={href("/exceptions")}>View all {open.length}</Link></div>}
          </section>

          <section className="card" aria-labelledby="glance-h">
            <div className="card-h"><h2 id="glance-h">Issue at a glance</h2><span className="sub">every value is cited</span></div>
            <div className="card-b"><dl className="kv">{glance.map((g) => <div key={g.k}><dt>{g.k}</dt><dd className="num">{g.v}</dd></div>)}</dl></div>
          </section>
        </div>
      </div>

      {role !== "approver" && readyCard}
    </div>
  );
}
