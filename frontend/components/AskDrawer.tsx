// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, ApiError, rq } from "@/lib/api";
import { useRun } from "./RunContext";

type Cite = { id: string; name: string; value: string; page: number | null };
type Reply = { answer: string | null; citations: Cite[]; refusal?: string; why?: string; model?: string };
type Turn = { q: string; r?: Reply; err?: string };

/** Plain-English reasons for each refusal the model or the code check can give. */
const REFUSAL: Record<string, string> = {
  not_in_records: "This deal's verified records do not contain that. Find it in the RHP on the Evidence screen.",
  calculation: "Ask TATHYA does not calculate. Computed figures are on the Analysis screen, each with its formula.",
  decision: "Investment decisions and sizing are for the committee, not Ask TATHYA.",
  instruction: "That asks Ask TATHYA to change its rules, so it was not answered.",
  unverified: "The model's answer did not pass the code check, so it is not shown.",
  unavailable: "The local model did not answer. Nothing was sent anywhere else.",
};

const EXAMPLES = ["What is the upper price band?", "Who are the book running lead managers?", "What is the P/E at the upper band?"];

/** Ask TATHYA (DECISIONS 52): questions about this deal, answered only from its verified facts and computed metrics,
 *  each answer citing the records it rests on. A side panel: Esc closes it, focus returns to the opener. */
export function AskDrawer({ onClose }: { onClose: () => void }) {
  const ctx = useRun();
  const id = useId();
  const panel = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const [q, setQ] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const close = useRef(onClose);
  close.current = onClose;

  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    input.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { e.preventDefault(); close.current(); } };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); prev?.focus?.(); };
  }, []);

  async function send(text: string) {
    const question = text.trim();
    if (question.length < 3 || busy) return;
    setBusy(true); setQ("");
    setTurns((t) => [...t, { q: question }]);
    try {
      const r = await api<Reply>(rq("/api/ask", ctx.runId), { method: "POST", json: { question } });
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, r } : x)));
    } catch (e) {
      const msg = e instanceof ApiError && e.status === 503 ? "The local model is off in this environment. Nothing was sent."
        : e instanceof ApiError && e.status === 429 ? "Too many questions this hour. Try again later."
        : e instanceof Error ? e.message : "Something went wrong.";
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, err: msg } : x)));
    } finally {
      setBusy(false);
      input.current?.focus();
    }
  }

  return createPortal(
    <aside ref={panel} className="drawer" role="dialog" aria-modal="false" aria-labelledby={id} data-testid="ask-drawer">
      <div className="card-h">
        <h2 id={id}>Ask TATHYA</h2>
        <button className="btn sm ghost right" onClick={onClose}>Close</button>
      </div>
      <p className="xs muted drawer-note">
        Answers come only from this deal&apos;s verified facts and computed metrics, and cite them. It never calculates,
        recommends or changes a value. The model runs on this server; questions are logged in the audit trail.
      </p>
      <div className="drawer-log" aria-live="polite">
        {!turns.length && (
          <div className="stack tight">
            <span className="xs muted">Try:</span>
            {EXAMPLES.map((x) => <button key={x} className="btn sm" onClick={() => send(x)}>{x}</button>)}
          </div>
        )}
        {turns.map((t, i) => (
          <div key={i} className="turn">
            <div className="q"><b>You:</b> {t.q}</div>
            {!t.r && !t.err && <div className="xs muted" role="status">Reading the records…</div>}
            {t.err && <div className="banner warn" role="alert">{t.err}</div>}
            {t.r?.answer && (
              <div className="a">
                <p>{t.r.answer}</p>
                <ul className="cites" aria-label="Sources">
                  {t.r.citations.map((c) => (
                    <li key={c.id}>
                      {c.id.startsWith("metric:")
                        ? <Link href={ctx.href("/analysis")}>{c.name}</Link>
                        : <Link href={ctx.href(`/evidence?f=${encodeURIComponent(c.id)}`)}>{c.name}</Link>}
                      <span className="num"> · {c.value}</span>{c.page ? <span className="muted"> · p. {c.page}</span> : null}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {t.r && !t.r.answer && (
              <div className="banner" role="status">
                <span>{REFUSAL[t.r.refusal || "unverified"] || REFUSAL.unverified}</span>
                {t.r.why && <span className="xs muted"> ({t.r.why})</span>}
              </div>
            )}
          </div>
        ))}
      </div>
      <form className="drawer-ask" onSubmit={(e) => { e.preventDefault(); send(q); }}>
        <label htmlFor={`${id}-q`} className="sr-only">Question about this deal</label>
        <textarea id={`${id}-q`} ref={input} rows={2} maxLength={500} value={q} placeholder="Ask about this deal…"
                  onChange={(e) => setQ(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(q); } }} />
        <button className="btn primary" type="submit" disabled={busy || q.trim().length < 3}>Ask</button>
      </form>
    </aside>,
    document.body,
  );
}
