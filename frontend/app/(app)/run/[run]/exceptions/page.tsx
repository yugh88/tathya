// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Field } from "@/components/Modal";
import { useRun } from "@/components/RunContext";
import { useSession } from "@/components/Session";
import { Severity } from "@/components/Status";
import { Empty, ErrorState, Loading, PageHead } from "@/components/ui";
import { api, downloadOutput, rq } from "@/lib/api";
import { fmtFact } from "@/lib/format";
import { summariseImpact } from "@/lib/impact";
import { useAction, useExceptions, useOutputs } from "@/lib/store";

const SEV: Record<string, number> = { critical: 0, high: 1, medium: 2, low: 3 };
const KIND_SHORT: Record<string, string> = { conflict: "Conflict", missing: "Missing", stale: "Stale", low_confidence: "Low confidence", unsupported: "Unsupported calc", policy_breach: "Policy" };

function raisedAt(runId: string) {
  const m = /RUN-(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/.exec(runId);
  if (!m) return "at extraction";
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]));
  return d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" });
}

export default function Exceptions() {
  const { run, runId, view, error, href } = useRun();
  const exc = useExceptions(runId, view);
  const outs = useOutputs(runId);
  const { toast } = useSession();
  const [tab, setTab] = useState<"open" | "resolved">("open");
  const [kind, setKind] = useState<string | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  useEffect(() => { const e = new URLSearchParams(window.location.search).get("e"); if (e) setSel(e); }, []);
  const items = useMemo(() => ((exc.data?.items || []) as any[]).slice().sort((a, b) => (SEV[a.severity] ?? 9) - (SEV[b.severity] ?? 9)), [exc.data]);
  if (error || exc.error) return <ErrorState msg={error || (exc.error as Error).message} />;
  if (!run || !exc.data) return <Loading rows={8} />;
  const D = exc.data;
  const shown = items.filter((e) => (tab === "open" ? e.status === "open" : e.status !== "open") && (!kind || e.kind === kind));
  const current = shown.find((e) => e.exc_id === sel) || shown[0] || null;
  const report = (outs.data?.files || []).find((f: any) => /exception/i.test(f.name) && /\.pdf$/i.test(f.name)) || (outs.data?.files || []).find((f: any) => /exception/i.test(f.name));
  const label = (e: any) => run.facts[e.subject]?.field_name || run.metrics.find((m: any) => m.metric_id === e.subject)?.metric
    || run.policy.tests.find((t: any) => t.rule_id === e.subject)?.rule || (e.subject === "policy" ? "Investment Policy version" : e.subject);
  const blocks = (e: any) => {
    if (e.subject === "policy") return "All policy checks";
    const r = e.blocks.rules.map((id: string) => run.policy.tests.findIndex((t: any) => t.rule_id === id) + 1).filter((n: number) => n > 0);
    if (r.length) return `Policy check${r.length > 1 ? "s" : ""} ${r.join(", ")}`;
    return e.blocks.metrics.length ? `${e.blocks.metrics.length} metric${e.blocks.metrics.length > 1 ? "s" : ""}` : "—";
  };
  return (
    <div className="page">
      <PageHead title="Exceptions" purpose="Anything the system will not decide on its own. Each one closes only with a reviewer's choice and reason.">
        <button className="btn" disabled={!report} title={report ? report.name : "Regenerate the outputs to build the exception report"}
          onClick={() => report && downloadOutput(runId, report.name).catch((e) => toast(e.message))}>Download exception report</button>
      </PageHead>
      <div className="row" style={{ flexWrap: "wrap", gap: 6 }}>
        <div className="row" role="group" aria-label="Open or resolved" style={{ gap: 6 }}>
          <button className="fchip" aria-pressed={tab === "open"} onClick={() => setTab("open")}>Open <span className="ct">{D.open}</span></button>
          <button className="fchip" aria-pressed={tab === "resolved"} onClick={() => setTab("resolved")}>Resolved <span className="ct">{D.resolved}</span></button>
        </div>
        <span style={{ width: 12 }} />
        <div className="row" role="group" aria-label="Exception type" style={{ flexWrap: "wrap", gap: 6 }}>
          {Object.entries(D.types as Record<string, string>).map(([k, l]) => (
            <button key={k} className="fchip" aria-pressed={kind === k} onClick={() => setKind(kind === k ? null : k)}>{l} <span className="ct">{D.open_by_type[k]}</span></button>
          ))}
        </div>
      </div>
      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1.35fr) minmax(0, 1fr)", alignItems: "start" }}>
        <section className="card" aria-label="Exceptions">
          {shown.length === 0 ? <Empty title={tab === "open" ? "Nothing open here." : "Nothing resolved yet."}>{kind ? "Clear the type filter to see the rest." : ""}</Empty> : (
            <table data-testid="exceptions">
              <thead><tr><th>Severity</th><th>Type</th><th>Item</th><th>Blocks</th><th className="r">Raised</th></tr></thead>
              <tbody>
                {shown.map((e) => (
                  <tr key={e.exc_id} className={"click" + (current?.exc_id === e.exc_id ? " sel" : "")} onClick={() => setSel(e.exc_id)} tabIndex={0}
                      onKeyDown={(k) => { if (k.key === "Enter") setSel(e.exc_id); }} aria-selected={current?.exc_id === e.exc_id} data-testid="exc-row">
                    <td><Severity level={e.severity} /></td>
                    <td>{KIND_SHORT[e.kind] || e.kind}</td>
                    <td><b>{label(e)}</b><div className="small muted clamp2">{e.message}</div></td>
                    <td className="small">{blocks(e)}</td>
                    <td className="r num small muted">{raisedAt(runId)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        {current ? <Resolve key={current.exc_id} e={current} label={label(current)} /> : <section className="card"><Empty title="Choose an exception" /></section>}
      </div>
      <p className="xs muted">Derived items (low-confidence critical fields, failed policy checks) close in <Link href={href("/evidence?filter=review")}>Evidence</Link> and <Link href={href("/policy")}>Policy</Link>.</p>
    </div>
  );
}

function Resolve({ e, label }: { e: any; label: string }) {
  const { run, runId, view, href } = useRun();
  const { user, unit, toast } = useSession();
  const f = run.facts[e.subject];
  const isField = !!f;
  const sources = useMemo(() => {
    const out: { key: string; value: string; where: string; rank: number | null; note?: string }[] = [];
    const rankOf = (file?: string) => run.documents.find((d: any) => d.filename === file)?.hierarchy_rank ?? null;
    if (e.candidates?.length) {
      e.candidates.forEach((c: any, i: number) => out.push({ key: `c${i}`, value: String(c.value), where: `${c.source || c.file || "source"}${c.page ? ` p.${c.page}` : ""}`,
        rank: c.rank ?? rankOf(c.source || c.file), note: c.extractor }));
    } else if (f && f.original_value != null) {
      out.push({ key: "x", value: String(f.original_value), where: `${f.source?.file || "source"}${f.source?.page ? ` p.${f.source.page}` : ""}`, rank: rankOf(f.source?.file) });
    }
    return out.sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99));
  }, [e, f, run.documents]);
  const [pick, setPick] = useState<string>(sources[0]?.key || "other");
  const [other, setOther] = useState("");
  const [why, setWhy] = useState("");
  const preview = useQuery({ queryKey: ["impact", runId, e.subject], queryFn: () => api(rq(`/api/impact?subject=${encodeURIComponent(e.subject)}`, runId)), enabled: isField, staleTime: 60_000 });
  const act = useAction(runId, (r) => toast(summariseImpact(r as any)), (m) => toast(m));
  const canResolve = !view && (user!.role === "reviewer" || user!.role === "approver") && !e.derived && e.status === "open";
  const value = pick === "other" ? other.trim() : sources.find((s) => s.key === pick)?.value || "";
  const fmt = (v: string) => (f ? fmtFact(v, f.unit, unit) : v);
  const P = preview.data;
  return (
    <section className="card" aria-labelledby="rh" data-testid="resolve">
      <div className="card-h"><h2 id="rh">{e.status === "open" ? "Resolve" : "Resolved"}: {label}</h2><Severity level={e.severity} /></div>
      <div className="card-b stack">
        <p className="small muted">{e.message}</p>
        {e.status !== "open" ? (
          <p className="small">{e.resolution ? JSON.stringify(e.resolution) : "Resolved with a rationale; see Review & audit for who, when and the version."}</p>
        ) : e.derived ? (
          <p className="small">This item closes where it lives: {e.kind === "low_confidence"
            ? <Link href={href(`/evidence?f=${encodeURIComponent(e.subject)}`)}>confirm or correct the field in Evidence</Link>
            : <Link href={href("/policy")}>the policy check in Policy</Link>}.</p>
        ) : (
          <>
            {isField && (
              <table>
                <thead><tr><th /><th>Source</th><th>Rank</th><th className="r">Value</th></tr></thead>
                <tbody>
                  {sources.map((s) => (
                    <tr key={s.key} className={pick === s.key ? "sel" : undefined}>
                      <td><input type="radio" name="pick" checked={pick === s.key} onChange={() => setPick(s.key)} aria-label={`Use ${s.where}`} /></td>
                      <td>{s.where}{s.note && <div className="xs muted">{s.note}</div>}</td>
                      <td className="num">{s.rank ?? "—"}</td>
                      <td className="r num"><b>{fmt(s.value)}</b></td>
                    </tr>
                  ))}
                  <tr className={pick === "other" ? "sel" : undefined}>
                    <td><input type="radio" name="pick" checked={pick === "other"} onChange={() => setPick("other")} aria-label="Enter another value" /></td>
                    <td colSpan={2}>Enter another value</td>
                    <td className="r">{pick === "other" ? <input value={other} onChange={(x) => setOther(x.target.value)} placeholder={f?.unit ? `base units (${f.unit})` : "value"} style={{ width: 140 }} data-testid="other-value" /> : "—"}</td>
                  </tr>
                </tbody>
              </table>
            )}
            {isField && sources.length > 0 && <p className="xs muted">Rank is the source hierarchy (1 = RHP). It orders the list; it is not a recommendation.</p>}
            {!isField && <p className="small">There is no single value to pick: resolving records the reviewer&apos;s decision and reason as a new version.{e.kind === "policy_breach" ? " The policy conclusion stays BLOCKED while the policy itself is a placeholder." : ""}</p>}
            <Field label="Rationale (required)"><textarea rows={3} value={why} onChange={(x) => setWhy(x.target.value)} data-testid="rationale" disabled={!canResolve} /></Field>
            <p className="xs muted">Recorded with your name, the time and version {run.state.current_version + 1}. The original values are kept.</p>
            <div className="row">
              <button className="btn primary" data-testid="resolve-btn" disabled={!canResolve || why.trim().length < 5 || (isField && !value) || act.isPending}
                onClick={() => act.mutate({ kind: "resolve", exc: e.exc_id, field: e.subject, value: isField ? value : "decision recorded", reason: why.trim() })}>
                {act.isPending ? "Saving…" : isField ? (pick === "other" ? "Use entered value" : `Accept ${sources.find((s) => s.key === pick)?.where.split(" p.")[0] ?? ""} value`) : "Record decision"}
              </button>
              {user!.role === "analyst" && <button className="btn" onClick={() => act.mutate({ kind: "comment", subject: e.exc_id, text: why.trim() || "Escalated to reviewer" })}>Escalate to reviewer</button>}
            </div>
            {!canResolve && <p className="xs muted">{view ? "Viewing an earlier version: read-only." : "Only a reviewer or approver resolves an exception (enforced by the API)."}</p>}
          </>
        )}
        {isField && P && (
          <p className="small muted" style={{ borderTop: "1px solid var(--line-2)", paddingTop: 10 }} data-testid="reruns">
            After this: {P.metrics.length} calculation{P.metrics.length === 1 ? "" : "s"}{P.rules.length ? ` and ${P.rules.length} policy check${P.rules.length > 1 ? "s" : ""}` : ""} re-run
            {P.note_sections.length ? ` · IC note ${P.note_sections.join(", ")}` : ""}{P.working_tabs.length ? ` and Working tabs ${P.working_tabs.join(", ")}` : ""} are marked for regeneration.
          </p>
        )}
        {isField && <Link className="small" href={href(`/evidence?f=${encodeURIComponent(e.subject)}`)}>Open the value beside its page →</Link>}
      </div>
    </section>
  );
}
