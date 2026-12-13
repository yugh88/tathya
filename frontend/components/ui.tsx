"use client";
import Link from "next/link";
import { useState } from "react";
import { LEGEND, type Status as S } from "@/lib/status";
import { Status } from "./Status";

/** A card: header (title, one-line purpose, actions) and body, as in the approved mocks. */
export function Card({ id, title, purpose, actions, children, flush, tone, footer }: {
  id?: string; title: React.ReactNode; purpose?: React.ReactNode; actions?: React.ReactNode; children?: React.ReactNode;
  flush?: boolean; tone?: "warn" | "fail"; footer?: React.ReactNode;
}) {
  const hid = id ? `${id}-h` : undefined;
  return (
    <section id={id} className={"card" + (tone ? ` tone-${tone}` : "")} aria-labelledby={hid}>
      <header className="card-h">
        <h2 id={hid}>{title}</h2>{purpose && <span className="sub">{purpose}</span>}
        {actions && <div className="actions">{actions}</div>}
      </header>
      {children !== undefined && (flush ? children : <div className="card-b">{children}</div>)}
      {footer && <div className="card-f">{footer}</div>}
    </section>
  );
}

export function StatusChip({ s, tag }: { s: S; tag?: string }) {
  return <Status s={s} tag={tag} />;
}

export function Legend() {
  return (
    <ul className="stack tight" aria-label="Status legend">
      {LEGEND.map(([s, m]) => <li key={s} className="row top"><Status s={s} /><span className="small muted">{m}</span></li>)}
    </ul>
  );
}

export function Details({ summary, children, open, id }: { summary: React.ReactNode; children: React.ReactNode; open?: boolean; id?: string }) {
  return (
    <details className="details" open={open} id={id}>
      <summary className="small" style={{ cursor: "pointer", padding: "6px 0" }}>{summary}</summary>
      <div style={{ paddingTop: 8 }}>{children}</div>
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
    <button className="linkish small" onClick={() => setAll(!all)} aria-expanded={all}>
      {all ? "Show fewer" : `Show ${items.length - max} ${label}`}
    </button>
  );
  return (
    <>
      {shown.map(render)}
      {btn && (cols ? <tr><td colSpan={cols}>{btn}</td></tr> : btn)}
    </>
  );
}

const BANNER = { stale: "warn", old: "warn", blocked: "blocked", info: "info", warn: "warn", fail: "fail" } as const;
export function Banner({ kind, children, action }: { kind: keyof typeof BANNER; children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className={`banner ${BANNER[kind]}`} role={kind === "info" ? "status" : "alert"}>
      <div>{children}</div>
      {action && <div className="act">{action}</div>}
    </div>
  );
}

export function Tile({ href, label, value, sub }: { href: string; label: string; value: React.ReactNode; sub?: React.ReactNode; status?: string }) {
  return (
    <Link href={href} className="tile">
      <span className="k">{label}</span>
      <span className="v num"><b>{value}</b>{sub && <span className="muted"> {sub}</span>}</span>
    </Link>
  );
}

/** Skeleton in the shape of a page: header, a banner line and two cards. */
export function Loading({ rows = 6 }: { rows?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading">
      <div className="head"><div style={{ width: 320 }}><div className="sk" style={{ height: 22, width: 180 }} /><div className="sk sk-line" style={{ width: 300 }} /></div></div>
      <div className="card"><div className="card-h"><div className="sk" style={{ height: 14, width: 160 }} /></div>
        <div className="card-b">{Array.from({ length: rows }, (_, i) => <div key={i} className="sk sk-line" style={{ width: `${90 - (i % 3) * 12}%` }} />)}</div></div>
    </div>
  );
}

export function ErrorState({ msg }: { msg: string }) {
  return (
    <div className="card"><div className="empty"><b>This page could not load.</b>{msg}. Check that the API is running, then reload.</div></div>
  );
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return <div className="empty"><b>{title}</b>{children}</div>;
}

export function PageHead({ title, purpose, children }: { title: React.ReactNode; purpose: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div className="head">
      <div><h1>{title}</h1><p>{purpose}</p></div>
      {children && <div className="actions">{children}</div>}
    </div>
  );
}
