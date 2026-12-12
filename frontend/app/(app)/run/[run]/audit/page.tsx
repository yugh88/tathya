"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import Productivity from "@/components/Productivity";
import { useRun } from "@/components/RunContext";
import { Card, Details, ErrorState, Loading, PageHead, ShowMore, StatusChip } from "@/components/ui";
import { api, download, markSeen, rq } from "@/lib/api";

const KIND: Record<string, string> = { extracted: "Extracted", correct: "Corrected", mark_na: "Marked N.A.", resolve: "Conflict resolved" };

function excTarget(e: any, run: any, href: (p: string) => string): string | null {
  if (e.type?.startsWith("policy")) return href("/policy");
  if (run.metrics.some((m: any) => m.metric_id === e.subject)) return href(`/calculations?m=${encodeURIComponent(e.subject)}`);
  const fid = String(e.subject).split(", ")[0];
  if (run.facts[fid]) return href(`/evidence?f=${encodeURIComponent(fid)}`);
  return null;
}

export default function Audit() {
  const { run, runId, loading, error, href, setView, view } = useRun();
  const [a, setA] = useState<any>(null);
  const [ev, setEv] = useState<any>(null);
  const [q, setQ] = useState("");
  const [onlyPeople, setOnlyPeople] = useState(true);
  const [hash, setHash] = useState("");
  useEffect(() => { setHash(window.location.hash.slice(1)); markSeen(runId, "history"); }, [runId]);
  useEffect(() => { api(rq("/api/audit?limit=2000", runId)).then(setA).catch(() => setA({ items: [] })); }, [runId, run?.state?.current_version]);
  useEffect(() => { api("/api/metrics/eval").then(setEv).catch(() => setEv({})); }, []);
  useEffect(() => { if (hash) setTimeout(() => document.getElementById(hash)?.scrollIntoView({ block: "start" }), 120); }, [hash, run]);
  if (error) return <ErrorState msg={error} />;
  if (loading || !run) return <Loading />;
  const st = run.state;
  const items = (a?.items || []).filter((e: any) => (!onlyPeople || !e.actor.startsWith("system:")) && (!q || JSON.stringify(e).toLowerCase().includes(q.toLowerCase())));
  const isRef = ev?.deal && ev.deal === run.config?.deal?.id;
  return (
    <div className="stack">
      <PageHead title="Audit & History" purpose="Every version of this run, who made it and why; the tamper-evident audit chain; and the records behind the evaluation." />
      <Card id="versions" title="Versions" purpose="Version 1 is the run as extracted. Each change to a value makes the next version. Open any version to see every section as it was." flush>
        <table>
          <thead><tr><th>Version</th><th>Change</th><th>By</th><th>Before → after</th><th>Reason</th><th>Approved</th><th /></tr></thead>
          <tbody>
            <ShowMore items={[...st.versions].reverse()} cols={7} label="earlier versions" render={(v: any) => (
              <tr key={v.version} className={v.version === st.version ? "sel" : undefined}>
                <td className="tabular"><b>v{v.version}</b>{v.version === st.current_version && <span className="small muted"> · current</span>}</td>
                <td>{KIND[v.kind] || v.kind}{v.subject && <> · {run.facts[v.subject] ? <Link href={href(`/evidence?f=${encodeURIComponent(v.subject)}`)}>{run.facts[v.subject].field_name}</Link> : v.subject}</>}</td>
                <td className="small">{v.user}{v.at && <div className="muted">{v.at.slice(0, 16).replace("T", " ")} UTC</div>}</td>
                <td className="small tabular">{v.kind === "extracted" ? "" : <><s className="muted">{String(v.before ?? "–")}</s> → <b>{String(v.after ?? "–")}</b></>}</td>
                <td className="small">{v.reason}</td>
                <td>{(st.approved_versions || []).includes(v.version) ? <span className="chip st pass mini">approved</span> : ""}</td>
                <td>{v.version === st.version ? <span className="small muted">on screen</span>
                  : <button onClick={() => setView(v.version === st.current_version ? null : v.version)}>{v.version === st.current_version ? "Back to current" : "View"}</button>}</td>
              </tr>
            )} />
          </tbody>
        </table>
      </Card>

      <Card id="chain" title="Audit chain" purpose="Every action and output build is a hash-chained event; editing or deleting any earlier event breaks the chain from that point."
        actions={<button onClick={() => download("/api/audit/export.csv", "audit_trail.csv")}>Export CSV</button>}>
        {!a?.head ? <Loading /> : (
          <div className="row wrap">
            <StatusChip s={a.intact ? "PASS" : "FAIL"} tag={a.intact ? "hash chain verified" : `chain broken at #${a.broken_at}`} />
            <span className="small muted tabular">{a.events} events in the chain · head {a.head.slice(0, 12)}… · {a.items.length} about this run</span>
          </div>
        )}
      </Card>

      <Details summary={`Details: event log for this run (${items.length})`} open={hash === "events"} id="events">
        <div className="row wrap" style={{ marginBottom: 10 }}>
          <input placeholder="Filter (field, user, action)…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter events" />
          <label className="small"><input type="checkbox" checked={onlyPeople} onChange={(e) => setOnlyPeople(e.target.checked)} /> people&apos;s actions only</label>
        </div>
        <div className="timeline">
          {items.length === 0 && <p className="muted small">No events match.</p>}
          <ShowMore items={items} max={20} label="more events" render={(e: any) => (
            <div key={e.seq} className="ev-item">
              <div className="row wrap small"><b>#{e.seq}</b><span>{new Date(e.timestamp).toLocaleString("en-IN")}</span><span className="chip">{e.actor}</span><b>{e.action}</b><span className="muted">{e.subject}</span>
                {e.page_or_section && <span className="muted tabular">{e.page_or_section}</span>}</div>
              {(e.before !== null || e.after !== null) && (
                <div className="small tabular" style={{ overflowWrap: "anywhere" }}>
                  {e.before !== null && <s className="muted">{JSON.stringify(e.before)}</s>}{e.before !== null && e.after !== null && " → "}{e.after !== null && <span>{JSON.stringify(e.after)}</span>}
                </div>
              )}
              {e.reason && <div className="small muted">{e.reason}</div>}
            </div>
          )} />
        </div>
      </Details>

      <Details summary="Details: evaluation on the gold set" open={hash === "evaluation"} id="evaluation">
        {!isRef ? <p className="small">No gold labels exist for this RHP, so its accuracy has not been measured. The evaluation below is for the reference deal only.</p> : null}
        {ev?.extraction ? (
          <div className="stack small">
            <p><b>{(ev.extraction.accuracy * 100).toFixed(1)}%</b> of {ev.extraction.n} gold-labelled fields correct on the reference deal ({ev.extraction.correct}/{ev.extraction.n}); critical {ev.extraction.critical_correct}/{ev.extraction.critical_n}; page right when the value is right {(ev.extraction.page_correct_given_value_correct * 100).toFixed(1)}%. Gold labels are team-made, not the organiser&apos;s answer key.</p>
            {ev.extraction.misses?.length > 0 && (
              <table><thead><tr><th>Missed field</th><th>Expected</th><th>Got</th></tr></thead>
                <tbody>{ev.extraction.misses.map((m: any) => (
                  <tr key={m.field_id}><td>{isRef && run.facts[m.field_id] ? <Link href={href(`/evidence?f=${m.field_id}`)}>{m.field_id}</Link> : m.field_id}</td>
                    <td>{(m.expected || []).join(", ")}</td><td className="muted">{String(m.got).slice(0, 160)}</td></tr>))}</tbody></table>
            )}
            <p className="muted">Full results, including the locked held-out sets: eval/report.md.</p>
          </div>
        ) : <Loading />}
      </Details>

      <Details summary={`Details: source documents (${run.documents.length})`} id="documents">
        <table>
          <thead><tr><th>File</th><th>Type</th><th>Confidentiality</th><th className="num">Pages</th><th className="num">Rank</th><th>SHA-256</th></tr></thead>
          <tbody>{run.documents.map((d: any, i: number) => (
            <tr key={`${d.doc_id}-${i}`}><td><b>{d.filename}</b>{d.url && <div className="small"><a href={d.url} target="_blank" rel="noreferrer noopener">source</a></div>}</td><td>{d.doc_type}</td>
              <td><span className={`chip ${d.confidentiality === "Public" ? "pass" : "manual"}`}>{d.confidentiality}</span>{d.synthetic && <span className="badge-syn">SYNTHETIC</span>}</td>
              <td className="num">{d.pages ?? "–"}</td><td className="num">{d.hierarchy_rank}</td>
              <td className="small" style={{ fontFamily: "var(--mono)" }} title={d.sha256}>{d.sha256.slice(0, 12)}…</td></tr>
          ))}</tbody>
        </table>
        {run.rejected?.length > 0 && <p className="small">Rejected at quarantine: {run.rejected.map((r: any) => `${r.file} (${r.reason})`).join("; ")}</p>}
      </Details>

      <Details summary={`Details: all exceptions (${run.exceptions.length}; ${run.exceptions.filter((e: any) => e.status === "open").length} open)`} id="exceptions">
        <table>
          <thead><tr><th>ID</th><th>Type</th><th>Subject</th><th>Message</th><th>Status</th></tr></thead>
          <tbody>{run.exceptions.map((e: any) => {
            const t = excTarget(e, run, href);
            return (
              <tr key={e.exc_id}><td className="small tabular">{e.exc_id}</td><td className="small">{e.type.replace(/_/g, " ")}</td>
                <td className="small">{t ? <Link href={t}>{e.subject}</Link> : e.subject}</td><td className="small">{e.message}</td>
                <td><StatusChip s={e.status === "open" ? "MANUAL REVIEW" : "PASS"} tag={e.status} /></td></tr>
            );
          })}</tbody>
        </table>
      </Details>

      <Details summary="Details: productivity and the team time study" open={hash === "productivity"} id="productivity">
        <Productivity />
      </Details>
      {view && <p className="small muted">Viewing version {view}.</p>}
    </div>
  );
}
