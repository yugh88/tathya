"use client";
import Link from "next/link";
import { useState } from "react";
import { LEGEND, TONE, type Status } from "@/lib/status";

/** Every section on a page is one card: a header, a one-line purpose, its own actions. */
export function Card({ id, title, purpose, actions, children, flush, tone }: {
  id?: string; title: React.ReactNode; purpose?: React.ReactNode; actions?: React.ReactNode; children?: React.ReactNode;
  flush?: boolean; tone?: "warn" | "fail";
}) {
  const hid = id ? `${id}-h` : undefined;
  return (
    <section id={id} className={"card sc" + (flush ? " flush" : "") + (tone ? ` tone-${tone}` : "")} aria-labelledby={hid}>
      <header className="sc-head">
        <div className="sc-title"><h2 id={hid}>{title}</h2>{purpose && <p className="sc-purpose">{purpose}</p>}</div>
        {actions && <div className="sc-actions">{actions}</div>}
      </header>
      {children !== undefined && <div className="sc-body">{children}</div>}
    </section>
  );
}

export function StatusChip({ s, tag }: { s: Status; tag?: string }) {
  return (
    <span className="status-wrap">
      <span className={`chip st ${TONE[s]}`}>{s}</span>
      {tag && <span className="tag">{tag}</span>}
    </span>
  );
}

/** The status legend: shown in every workspace so each chip reads the same everywhere. */
export function Legend({ compact }: { compact?: boolean }) {
  return (
    <div className={"legend" + (compact ? " compact" : "")} aria-label="Status legend">
      <div className="legend-h">Status legend</div>
      <ul>
        {LEGEND.map(([s, m]) => <li key={s}><span className={`chip st ${TONE[s]}`}>{s}</span><span className="lm">{m}</span></li>)}
      </ul>
    </div>
  );
}

/** Secondary information stays behind an expander. */
export function Details({ summary, children, open, id }: { summary: React.ReactNode; children: React.ReactNode; open?: boolean; id?: string }) {
  return (
    <details className="details" open={open} id={id}>
      <summary>{summary}</summary>
      <div className="details-body">{children}</div>
    </details>
  );
}

/** At most `max` items before "Show N more". */
export function ShowMore<T>({ items, max = 7, render, label = "more", cols }: {
  items: T[]; max?: number; render: (t: T, i: number) => React.ReactNode; label?: string; cols?: number;
}) {
  const [all, setAll] = useState(false);
  const shown = all ? items : items.slice(0, max);
  const btn = items.length > max && (
    <button className="linkish more show-more" onClick={() => setAll(!all)} aria-expanded={all}>
      {all ? "Show fewer" : `Show ${items.length - max} ${label}`}
    </button>
  );
  return (
    <>
      {shown.map(render)}
      {btn && (cols ? <tr className="more-row"><td colSpan={cols}>{btn}</td></tr> : btn)}
    </>
  );
}

export function Banner({ kind, children, action }: { kind: "stale" | "old" | "blocked" | "info"; children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className={`banner ${kind}`} role={kind === "info" ? "status" : "alert"}>
      <div className="banner-text">{children}</div>
      {action && <div className="banner-action">{action}</div>}
    </div>
  );
}

export function Tile({ href, label, value, sub, status }: { href: string; label: string; value: React.ReactNode; sub: React.ReactNode; status?: Status }) {
  return (
    <Link href={href} className="card tile stat">
      <span className="muted small">{label}</span>
      <b>{value}</b>
      <span className="small">{sub}</span>
      {status && <span><span className={`chip st ${TONE[status]}`}>{status}</span></span>}
      <span className="tile-go small">See the evidence →</span>
    </Link>
  );
}

export function Loading() {
  return <div className="stack" aria-busy="true"><div className="skeleton" style={{ height: 28, width: "40%" }} /><div className="skeleton" style={{ height: 180 }} /><div className="skeleton" style={{ height: 120 }} /></div>;
}

export function ErrorState({ msg }: { msg: string }) {
  return <Card title="Could not load" purpose={msg}><p className="small">Check that the API is running and this run exists.</p></Card>;
}

export function PageHead({ title, purpose, children }: { title: string; purpose: string; children?: React.ReactNode }) {
  return (
    <div className="page-head">
      <div><h1>{title}</h1><p className="lede-1">{purpose}</p></div>
      {children && <div className="right row wrap">{children}</div>}
    </div>
  );
}
