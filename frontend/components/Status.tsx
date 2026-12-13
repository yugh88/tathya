// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
import { TONE, type Status as S } from "@/lib/status";

/** The one status chip used on every screen: a text label always, colour secondary. */
export function Status({ s, tag, title }: { s: S; tag?: string; title?: string }) {
  return (
    <span className="row" style={{ gap: 6, display: "inline-flex", flexWrap: "wrap" }}>
      <span className={`chip ${TONE[s]}`} title={title}>{s}</span>
      {tag && <span className="xs muted">{tag}</span>}
    </span>
  );
}

/** Severity of an exception (not a status): CRITICAL, MAJOR, MINOR. */
export function Severity({ level }: { level: string }) {
  const l = ({ critical: "CRITICAL", high: "MAJOR", medium: "MAJOR", major: "MAJOR", low: "MINOR", minor: "MINOR" } as Record<string, string>)[level] || level.toUpperCase();
  const tone = l === "CRITICAL" ? "fail" : l === "MAJOR" ? "cond" : "outline";
  return <span className={`chip ${tone}`}>{l}</span>;
}

/** Progress of a stage or a pipeline step (not a status): COMPLETE, NEEDS REVIEW, NOT STARTED, RUNNING, QUEUED, DONE. */
export function Progress({ p }: { p: "COMPLETE" | "NEEDS REVIEW" | "NOT STARTED" | "RUNNING" | "QUEUED" | "DONE" | "FAILED" }) {
  const tone = ({ COMPLETE: "pass", DONE: "pass", "NEEDS REVIEW": "rev", RUNNING: "rev", "NOT STARTED": "nf", QUEUED: "nf", FAILED: "fail" } as Record<string, string>)[p];
  return <span className={`chip ${tone}`}>{p}</span>;
}
