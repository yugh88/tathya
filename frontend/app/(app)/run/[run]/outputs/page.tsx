// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Field, Modal } from "@/components/Modal";
import { useRun } from "@/components/RunContext";
import { useSession } from "@/components/Session";
import { Status } from "@/components/Status";
import { Empty, ErrorState, Loading, PageHead } from "@/components/ui";
import { useRegenerate } from "@/components/Workspace";
import { api, downloadOutput, markSeen, rq } from "@/lib/api";
import { invalidateRun, useAction, useAudit, useExceptions, useNote, useOutputs } from "@/lib/store";
import { useQueryClient } from "@tanstack/react-query";

type Card = { title: string; re: RegExp; summary: (n: any) => React.ReactNode };
const nice = (n: string) => n.replace(/_/g, " ");
const kinds = (f: string) => ({ docx: "Word", pdf: "PDF", xlsx: "Excel", csv: "CSV", md: "Markdown" } as Record<string, string>)[f.split(".").pop() || ""] || f;

function sectionStale(s: any, st: any): boolean {
  const changed: string[] = st.stale.changed_fields || [];
  return (s.facts || []).some((f: any) => changed.includes(f.fid)) || (s.calcs || []).some((c: any) => st.stale.metrics.includes(c.mid))
    || (s.name === "Compliance status" && st.stale.rules.length > 0);
}

export default function Outputs() {
  const { run, runId, view, error, href } = useRun();
  const { user, toast } = useSession();
  const qc = useQueryClient();
  const note = useNote(runId, view);
  const outs = useOutputs(runId);
  const exc = useExceptions(runId, view);
  const audit = useAudit(runId);
  const regen = useRegenerate();
  const [sel, setSel] = useState(0);
  const [dlg, setDlg] = useState<null | "comment" | "edit" | "send">(null);
  const [text, setText] = useState("");
  const [why, setWhy] = useState("");
  const comment = useAction(runId, () => { toast(dlg === "send" ? "Sent for approval: the request is in the audit log" : "Comment added"); setDlg(null); }, (m) => toast(m));
  useEffect(() => { const h = Number(new URLSearchParams(window.location.search).get("s")); if (h) setSel(h - 1); }, []);
  const secs: any[] = useMemo(() => note.data?.sections || [], [note.data]);
  if (error) return <ErrorState msg={error} />;
  if (!run || !note.data) return <Loading rows={8} />;
  const st = run.state;
  const files: any[] = outs.data?.files || [];
  const built = outs.data?.version;
  const word = files.find((f) => /^IC_Note.*\.docx$/.test(f.name));
  const get = (n: string) => { markSeen(runId, "download"); downloadOutput(runId, n).catch((e) => toast(e.message)); };
  const filesStale = !!built && built !== st.current_version;
  const staleSecs = secs.filter((s) => !s.human_only && (sectionStale(s, st) || filesStale));
  const s = secs[Math.min(sel, secs.length - 1)];
  const isReviewer = user!.role === "reviewer";
  const canEdit = !view && (user!.role === "analyst" || user!.role === "reviewer");
  const setStatus = async (status: string) => {
    try { await api(rq(`/api/sections/${encodeURIComponent(s.name)}/status`, runId), { method: "POST", json: { status } }); toast(`${s.name}: ${status}`); invalidateRun(qc, runId); }
    catch (e: any) { toast(e.message); }
  };
  const saveNarrative = async () => {
    try { await api(rq(`/api/sections/${encodeURIComponent(s.name)}/narrative`, runId), { method: "POST", json: { text: text.trim(), reason: why.trim() } }); toast("Narrative saved; the system text is kept in the record"); setDlg(null); invalidateRun(qc, runId); }
    catch (e: any) { toast(e.message); }
  };
  const ex = exc.data;
  const cards: Card[] = [
    { title: "IC Note draft", re: /^IC_Note/, summary: () => <><b>{built ? `v${built}` : "not built"}</b> · {secs.filter((x) => !x.human_only).length} sections{staleSecs.length ? ` · ${staleSecs.length} stale` : ""}</> },
    { title: "IPO Working", re: /^IPO_Working/, summary: () => <><b>{built ? `v${built}` : "not built"}</b> · data, calculations, policy tests</> },
    { title: "Exception report", re: /^Exception_Report.*\.(pdf|csv|xlsx)$/, summary: () => <><b>{ex?.open ?? "…"} open</b> · {ex?.resolved ?? "…"} resolved</> },
    { title: "Audit trail", re: /^Audit_Trail/, summary: () => <><b>{audit.data?.items?.length ?? "…"} events</b> · hash-chained</> },
  ];
  const state = (x: any) => x.human_only ? <span className="chip outline">HUMAN ONLY</span>
    : x.name === "Compliance status" && run.policy.blocked ? <Status s="BLOCKED" />
    : (sectionStale(x, st) || filesStale) && x.status !== "reviewed" ? <Status s="STALE" />
    : x.status === "reviewed" ? <span className="chip pass">REVIEWED</span> : x.status === "returned" ? <span className="chip fail">RETURNED</span> : <span className="chip nf">DRAFT</span>;
  return (
    <div className="page">
      <PageHead title="Outputs" purpose="Drafts built from the approved templates. Facts, calculations and written narrative are labelled differently and every fact carries its page.">
        <button className="btn" onClick={regen.go} disabled={regen.busy || !regen.can || !!view || (!!built && !staleSecs.length)} data-testid="regen-stale">{regen.busy ? "Regenerating…" : !built ? `Build outputs at v${st.current_version}` : `Regenerate stale sections (${staleSecs.length})`}</button>
        <button className="btn primary" onClick={() => { setText(""); setDlg("send"); }} disabled={!canEdit || !!st.approval} title={st.approval ? "Already approved" : undefined}>Send for approval</button>
      </PageHead>
      {!built && <div className="banner info"><span>No files are built for this run yet. The sections below are the live draft at version {st.current_version}; build the outputs to get the stamped IC note, Working and reports.</span></div>}
      {filesStale && <div className="banner warn"><span className="chip cond">OUT OF DATE</span><span>These files were made from version {built}, and the deal is now at version {st.current_version}. Click Regenerate to remake every file from version {st.current_version}.</span></div>}

      {word && <section className="card dl-hero" data-testid="word-hero"><div className="card-b dl-hero-b">
        <div>
          <div className="dl-title">Investment Committee note: ready to download</div>
          <div className="small muted">A Word file you can open, edit and print. The PDF, the Excel working and the reports are below.</div>
        </div>
        <button className="btn primary dl-big" onClick={() => get(word.name)} title={nice(word.name)}>⬇ Download IC Note (Word)</button>
      </div></section>}

      <div className="grid g4">
        {cards.map((c) => {
          const fs = files.filter((f) => c.re.test(f.name) && !/\.md$/.test(f.name));
          return (
            <section key={c.title} className="card"><div className="card-b">
              <div className="k">{c.title}</div>
              <div className="num">{c.summary(null)}</div>
              <div className="row small" style={{ gap: 8, marginTop: 6 }}>
                {fs.length ? fs.map((f) => <button key={f.name} className={"btn sm" + (/\.docx$/.test(f.name) ? " primary" : "")} onClick={() => get(f.name)} title={nice(f.name)}>⬇ {kinds(f.name)}</button>)
                  : <span className="muted">not built yet</span>}
              </div>
            </div></section>
          );
        })}
      </div>

      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 0.7fr) minmax(0, 1.8fr)", alignItems: "start" }}>
        <section className="card" aria-labelledby="sec-h">
          <div className="card-h"><h2 id="sec-h">IC Note sections</h2></div>
          <table><tbody>
            {secs.map((x, i) => (
              <tr key={x.name} className={"click" + (i === sel ? " sel" : "")} onClick={() => setSel(i)} tabIndex={0} onKeyDown={(e) => { if (e.key === "Enter") setSel(i); }} data-testid="section-row">
                <td>{i + 1} {x.name}</td><td className="r">{state(x)}</td>
              </tr>
            ))}
          </tbody></table>
        </section>

        {s ? (
          <section className="card" aria-labelledby="sv-h" data-testid="section">
            <div className="card-h">
              <h2 id="sv-h">{sel + 1} · {s.name}</h2>{state(s)}
              <div className="actions">
                <span className="legend xs"><i className="lg fact" />Extracted fact <i className="lg calc" />Calculated <i className="lg lg-n" />Narrative</span>
                <button className="btn sm" onClick={regen.go} disabled={regen.busy || !regen.can || !!view} title="Rebuilds the whole note at the current version, so every section stays on one version">Regenerate section</button>
              </div>
            </div>
            <div className="card-b stack">
              {s.human_only ? <Empty title="Completed by the Investment Committee only.">{s.narrative[0]}</Empty> : (
                <>
                  {s.facts.length > 0 && <ul className="note-items facts">
                    {s.facts.map((f: any) => (
                      <li key={f.fid}><span className="k">{f.label}</span>{" "}
                        {f.value == null ? <Status s="NOT FOUND" /> : f.value === "N.A." ? <span className="chip outline">N/A</span> : <span className="u-fact num">{f.value}</span>}
                        {f.source && f.value != null && <sup><Link className="src" href={href(`/evidence?f=${encodeURIComponent(f.fid)}`)}>{f.source}</Link></sup>}</li>
                    ))}
                  </ul>}
                  {s.calcs.length > 0 && <ul className="note-items">
                    {s.calcs.map((c: any) => (
                      <li key={c.mid}><span className="k">{c.label}</span>{" "}
                        {c.value == null ? <Status s="NOT FOUND" /> : <span className="u-calc num">{c.value}</span>}
                        <sup><Link className="src" href={href(`/analysis?m=${encodeURIComponent(c.mid)}`)} title={c.formula}>calc</Link></sup>
                        {st.stale.metrics.includes(c.mid) && <> <Status s="STALE" /></>}</li>
                    ))}
                  </ul>}
                  {s.narrative?.length > 0 && (
                    <div className="narr" data-testid="narrative">
                      <span className="tag">{s.narrative_edited ? `NARRATIVE EDITED BY ${s.narrative_edited.by.toUpperCase()} · NOT A FACT` : "SYSTEM NARRATIVE · NOT A FACT"}</span>
                      {s.narrative.map((p: string, k: number) => <p key={k}>{p}</p>)}
                      {!s.narrative_edited && <p className="xs muted">Assembled by template from the facts and calculations above; it adds no new numbers. No language model writes this text.</p>}
                    </div>
                  )}
                </>
              )}
              <p className="small muted" style={{ borderTop: "1px solid var(--line-2)", paddingTop: 10 }}>Reviewer status: <b>{s.status === "draft" ? "Draft" : s.status === "reviewed" ? "Reviewed" : "Returned"}</b>
                {s.facts?.some((f: any) => f.value === "N.A.") && " · items marked N/A are not applicable to this issue, and are marked N/A in the Working"}</p>
            </div>
            {!s.human_only && (
              <div className="card-f row">
                <button className="btn" onClick={() => { setText(""); setDlg("comment"); }} disabled={user!.role === "auditor"}>Comment</button>
                <button className="btn" onClick={() => { setText((s.narrative || []).join("\n\n")); setWhy(""); setDlg("edit"); }} disabled={!canEdit}>Edit narrative</button>
                <span className="right row">
                  {isReviewer && s.status === "reviewed" && <button className="btn" onClick={() => setStatus("draft")}>Reopen</button>}
                  {isReviewer && s.status !== "returned" && s.status !== "reviewed" && <button className="btn" onClick={() => setStatus("returned")}>Return</button>}
                  <button className="btn primary" onClick={() => setStatus("reviewed")} disabled={!isReviewer || !!view || s.status === "reviewed"} title={isReviewer ? undefined : "Reviewer role only (enforced by the API)"} data-testid="mark-reviewed">Mark section reviewed</button>
                </span>
              </div>
            )}
          </section>
        ) : <section className="card"><Empty title="No sections" /></section>}
      </div>
      {dlg && (
        <Modal title={dlg === "edit" ? `Edit narrative: ${s.name}` : dlg === "send" ? `Send version ${st.current_version} for approval` : `Comment on ${s.name}`} onClose={() => setDlg(null)} width={dlg === "edit" ? 680 : 520}
          footer={<><button className="btn" onClick={() => setDlg(null)}>Cancel</button>
            {dlg === "edit" ? <button className="btn primary" onClick={saveNarrative} disabled={!text.trim() || why.trim().length < 5}>Save narrative</button>
              : <button className="btn primary" disabled={comment.isPending || (dlg === "comment" && text.trim().length < 2)}
                  onClick={() => comment.mutate({ kind: "comment", subject: dlg === "send" ? "approval_request" : `section:${s.name}`, text: dlg === "send" ? `v${st.current_version} sent for approval${text.trim() ? `: ${text.trim()}` : ""}` : text.trim() })}>{dlg === "send" ? "Send" : "Save"}</button>}</>}>
          {dlg === "edit" && <p className="small muted">Write prose only: numbers belong in the facts and calculations, which carry their pages. The system text is kept in the audit record; the edit makes you a maker on this run, so you cannot also approve it.</p>}
          {dlg === "send" && <p className="small muted">Records the request in the audit log. An approver who did not edit or review this run approves it on Review &amp; audit (maker ≠ checker, enforced by the API).{staleSecs.length ? ` ${staleSecs.length} section(s) are STALE: regenerate first so the approver sees current files.` : ""}</p>}
          <Field label={dlg === "edit" ? "Narrative" : dlg === "send" ? "Note to the approver (optional)" : "Comment"}><textarea rows={dlg === "edit" ? 8 : 3} value={text} onChange={(e) => setText(e.target.value)} /></Field>
          {dlg === "edit" && <Field label="Reason (required)"><input value={why} onChange={(e) => setWhy(e.target.value)} /></Field>}
        </Modal>
      )}
    </div>
  );
}
