// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { logout } from "@/lib/api";
import { day, issuerName } from "@/lib/format";
import { LEGEND } from "@/lib/status";
import { prefetchStage, useRuns } from "@/lib/store";
import { AskDrawer } from "./AskDrawer";
import { Modal } from "./Modal";
import { OwnerMark } from "./OwnerMark";
import { Status } from "./Status";
import { useRun } from "./RunContext";
import { useSession } from "./Session";

/** The seven stages in journey order, then Overview first: the rail of every screen. */
export const STAGES = [
  { path: "/documents", label: "Documents", key: "documents" },
  { path: "/evidence", label: "Evidence", key: "evidence" },
  { path: "/exceptions", label: "Exceptions", key: "exceptions" },
  { path: "/analysis", label: "Analysis", key: "analysis" },
  { path: "/policy", label: "Policy", key: "policy" },
  { path: "/outputs", label: "Outputs", key: "outputs" },
  { path: "/audit", label: "Review & audit", key: "review" },
] as const;

const ROLE = { analyst: "Analyst", reviewer: "Reviewer", approver: "Approver", auditor: "Auditor" } as const;

function firstName(name?: string) { return (name || "").split(/[ (]/)[0] || "?"; }

function useOutside(open: boolean, close: () => void) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const out = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) close(); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    document.addEventListener("mousedown", out); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", out); document.removeEventListener("keydown", esc); };
  }, [open, close]);
  return box;
}

function UserMenu({ onHelp }: { onHelp: () => void }) {
  const { user } = useSession();
  const [open, setOpen] = useState(false);
  const box = useOutside(open, () => setOpen(false));
  const first = firstName(user?.name);
  return (
    <div className="who" ref={box}>
      <button className="who-btn" aria-expanded={open} aria-haspopup="menu" onClick={() => setOpen(!open)}>
        <span className="role"><span className="sr-only">Account menu: </span>{first} · {user ? ROLE[user.role] : ""}</span>
        <span className="avatar" aria-hidden>{first.slice(0, 2).toUpperCase()}</span>
      </button>
      {open && (
        <div className="pop" role="menu" style={{ right: 0, top: 36 }}>
          <div className="card-b" style={{ padding: "6px 10px" }}><b>{user?.name}</b><div className="xs muted">Signed in as {user?.role}</div></div>
          <div className="sep-line" />
          <Link className="item" role="menuitem" href="/internal" onClick={() => setOpen(false)}>Internal data</Link>
          <button className="item" role="menuitem" onClick={() => { setOpen(false); onHelp(); }}>Keyboard shortcuts <kbd style={{ marginLeft: "auto" }}>?</kbd></button>
          <button className="item" role="menuitem" onClick={logout}>Sign out</button>
        </div>
      )}
    </div>
  );
}

function DealSwitcher() {
  const ctx = useRunSafe();
  const runs = useRuns();
  const [open, setOpen] = useState(false);
  const box = useOutside(open, () => setOpen(false));
  const s = ctx?.summary;
  const label = issuerName(s?.issuer) || (ctx ? "Loading…" : "Choose a deal");
  return (
    <div className="deal-sw" ref={box}>
      <button className="deal" aria-haspopup="listbox" aria-expanded={open} onClick={() => setOpen(!open)}>
        <b>{label}</b>{s?.board && <span className="tag">{s.board === "sme" ? "SME" : "Mainboard"}</span>}
        <span className="caret" aria-hidden>▼</span><span className="sr-only">Switch deal</span>
      </button>
      {open && (
        <div className="pop" role="listbox" aria-label="Deals" style={{ left: 0, top: 40, width: 340, maxHeight: 420, overflow: "auto" }}>
          {(runs.data || []).filter((d: any) => d.run_id).map((d: any) => (
            <Link key={d.run_id} href={`/run/${d.run_id}`} role="option" aria-selected={d.run_id === ctx?.runId} onClick={() => setOpen(false)}>
              <span className="ellipsis">{issuerName(d.issuer)}</span><span className="right xs muted">{d.status}</span>
            </Link>
          ))}
          <div className="sep-line" />
          <Link href="/" onClick={() => setOpen(false)}>All deals</Link>
        </div>
      )}
    </div>
  );
}

function useRunSafe() {
  try { return useRun(); } catch { return null; }
}

export function TopBar({ onHelp, onAsk }: { onHelp: () => void; onAsk?: () => void }) {
  const ctx = useRunSafe();
  const { health } = useSession();
  const s = ctx?.summary;
  const env = /ap-south-1/i.test(health.environment || "") ? "ap-south-1" : health.environment || "…";
  const synthetic = ctx?.run ? ctx.run.proposal?.synthetic !== false : true;
  return (
    <header className="top">
      <Link href="/" className="brand">TATHYA<small>IPO appraisal</small><span className="sr-only">: all deals</span></Link>
      <DealSwitcher />
      {s && (
        <span className="meta num" title={`Run ${s.run_id} · version ${s.version}${s.as_of ? ` · data as of ${day(s.as_of)}` : ""}`}>
          Run {s.run_id} · v{s.version}{s.viewing_old && <span className="old"> (current v{s.current_version})</span>}
          {s.as_of && <> · data as of {day(s.as_of)}</>}
        </span>
      )}
      <span className="spacer" />
      <span className="env" title="Where this instance runs and what data it may hold">
        {env} · public filings{synthetic ? " + synthetic limits" : ""}
      </span>
      {ctx && onAsk && <button className="btn" onClick={onAsk} aria-haspopup="dialog">Ask TATHYA</button>}
      <Link href="/analyse" className="btn">New appraisal</Link>
      <UserMenu onHelp={onHelp} />
    </header>
  );
}

const DOT = { Approved: "var(--pass)", "In review": "#C2883A", Extracting: "var(--faint)" } as Record<string, string>;

function Rail() {
  const ctx = useRunSafe();
  const runs = useRuns();
  const qc = useQueryClient();
  const path = usePathname();
  const here = ctx ? path.replace(`/run/${ctx.runId}`, "") : null;
  const st = ctx?.summary?.stages;
  const warm = (p: string) => ctx && prefetchStage(qc, ctx.runId, ctx.view, p);
  const count = (k: string) => {
    if (!st) return null;
    const g = st[k];
    if (k === "review") return null;
    const cls = k === "exceptions" && g.count ? "c warn" : (g.stale ? "c stale" : "c");
    return <span className={cls}>{g.count}{g.stale ? <span className="sr-only"> ({g.stale} stale)</span> : null}</span>;
  };
  return (
    <nav className="rail" aria-label="Appraisal stages and deals"><div className="rail-in">
      {ctx && (
        <>
          <h6>Appraisal</h6>
          <Link href={ctx.href("")} aria-current={here === "" ? "page" : undefined} onMouseEnter={() => warm("")}>
            <span className="n blank" aria-hidden /> Overview
          </Link>
          {STAGES.map((s, i) => {
            const done = !!st?.[s.key]?.done;
            return (
              <Link key={s.path} href={ctx.href(s.path)} aria-current={here === s.path ? "page" : undefined}
                    onMouseEnter={() => warm(s.path)} onFocus={() => warm(s.path)}>
                <span className={"n" + (done ? " done" : "")} aria-hidden>{done ? "✓" : i + 1}</span>
                {s.label}{done && <span className="sr-only"> (done)</span>}
                {count(s.key)}
              </Link>
            );
          })}
          <div className="div" />
        </>
      )}
      <h6>Deals</h6>
      {runs.isPending && <div className="help"><div className="sk sk-line" /><div className="sk sk-line" /></div>}
      {(runs.data || []).slice(0, 12).map((d: any) => {
        const inner = (<><span className="dot" style={{ background: DOT[d.status] || "var(--faint)" }} aria-hidden />
          <span className="nm">{issuerName(d.issuer)}</span><span className="st">{d.status}</span></>);
        return d.run_id
          ? <Link key={d.run_id} href={`/run/${d.run_id}`} className="deal-row" aria-current={d.run_id === ctx?.runId ? "true" : undefined}>{inner}</Link>
          : <div key={d.job_id} className="deal-row">{inner}</div>;
      })}
      {(runs.data || []).length > 12 && <Link href="/" className="help">All {(runs.data || []).length} deals</Link>}
      {ctx && <><div className="div" /><Link href={ctx.href("/start")} className="help">Guided path for judges</Link></>}
    </div></nav>
  );
}

function Shortcuts({ onClose }: { onClose: () => void }) {
  return (
    <Modal title="Keyboard shortcuts and statuses" onClose={onClose} width={640}>
      <div className="grid" style={{ gridTemplateColumns: "1fr 1.4fr", gap: 20, alignItems: "start" }}>
        <table><caption className="sr-only">Keyboard shortcuts</caption><thead><tr><th>Key</th><th>Does</th></tr></thead><tbody>
          {[["J / ↓", "next row"], ["K / ↑", "previous row"], ["Enter", "open the row"], ["C", "confirm the value"],
            ["E", "edit (correct with a reason)"], ["Esc", "close a panel"], ["Alt + 1…8", "Overview and the seven stages"], ["?", "this list"]]
            .map(([k, v]) => <tr key={k}><td><kbd>{k}</kbd></td><td>{v}</td></tr>)}
        </tbody></table>
        <ul className="stack tight" aria-label="Status legend" style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {LEGEND.map(([st, m]) => <li key={st} className="row top" style={{ gap: 8 }}><Status s={st} /><span className="small muted">{m}</span></li>)}
        </ul>
      </div>
    </Modal>
  );
}

/** Every signed-in screen: top bar, rail (stages of the open deal + the deals list) and the main column. */
export function AppShell({ children }: { children: React.ReactNode }) {
  const ctx = useRunSafe();
  const router = useRouter();
  const [help, setHelp] = useState(false);
  const [ask, setAsk] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (t?.closest("input,textarea,select,[contenteditable]")) return;
      if (e.key === "?" && !e.metaKey && !e.ctrlKey) { e.preventDefault(); setHelp(true); return; }
      if (!ctx || !e.altKey || e.metaKey || e.ctrlKey) return;
      const k = Number(/^Digit(\d)$/.exec(e.code)?.[1]);
      if (k === 1) { e.preventDefault(); router.push(ctx.href("")); }
      else if (k >= 2 && k <= 8) { e.preventDefault(); router.push(ctx.href(STAGES[k - 2].path)); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [ctx, router]);
  const s = ctx?.summary;
  return (
    <div className="app">
      <TopBar onHelp={() => setHelp(true)} onAsk={() => setAsk(true)} />
      <Rail />
      <main className="main" id="main" tabIndex={-1}>
        {s?.viewing_old && (
          <div className="banner warn" role="status" style={{ marginBottom: 16 }}>
            <b>Viewing v{s.version} (current is v{s.current_version}).</b>
            <span>Every screen shows version {s.version}. Changes apply to the current version only.</span>
            <span className="act"><button className="btn sm" onClick={() => ctx?.setView(null)}>Back to v{s.current_version}</button></span>
          </div>
        )}
        {children}
        <footer className="footer">
          <span>Prototype, not an official AU Bank product. Outputs are inputs for the IC decision, not investment advice.</span>
          {ctx && <span className="num">Run {ctx.runId}{s ? ` · v${s.version}` : ""}</span>}
          <OwnerMark />
        </footer>
      </main>
      {help && <Shortcuts onClose={() => setHelp(false)} />}
      {ask && ctx && <AskDrawer onClose={() => setAsk(false)} />}
    </div>
  );
}
