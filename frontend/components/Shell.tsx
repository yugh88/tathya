"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { logout } from "@/lib/api";
import { ATTENTION, CONFLICT_TYPES, STAGES, TABS, stageOf } from "./nav";
import { useRun } from "./RunContext";

function counts(run: any): Record<string, number> {
  if (!run) return {};
  const open = run.exceptions.filter((e: any) => e.status === "open");
  return {
    fields: (Object.values(run.facts) as any[]).filter((f) => ATTENTION.includes(f.validation_status) && !f.review).length,
    conflicts: open.filter((e: any) => CONFLICT_TYPES.includes(e.type)).length,
    exceptions: open.length,
    policy: run.policy.tests.filter((t: any) => t.status !== "PASS").length,
  };
}

function StageSwitcher({ path }: { path: string }) {
  const active = stageOf(path);
  const last = useRef<Record<string, string>>({});
  const refs = useRef<Record<string, HTMLAnchorElement | null>>({});
  const [ind, setInd] = useState<{ x: number; w: number } | null>(null);
  last.current[active.id] = path;
  useLayoutEffect(() => {
    const place = () => { const a = refs.current[active.id]; if (a) setInd({ x: a.offsetLeft, w: a.offsetWidth }); };
    place();
    window.addEventListener("resize", place);
    return () => window.removeEventListener("resize", place);
  }, [active.id]);
  return (
    <nav className="stages" aria-label="Stages">
      {ind && <span className="indicator" aria-hidden="true" style={{ width: ind.w, transform: `translateX(${ind.x}px)` }} />}
      {STAGES.map((s) => (
        <Link key={s.id} ref={(el) => { refs.current[s.id] = el; }} href={last.current[s.id] || s.tabs[0].href}
          aria-current={s.id === active.id ? "true" : undefined}>{s.label}</Link>
      ))}
    </nav>
  );
}

function Avatar() {
  const { user } = useRun();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const out = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", out); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", out); document.removeEventListener("keydown", esc); };
  }, [open]);
  const initials = (user?.name || "?").slice(0, 2).toUpperCase();
  return (
    <div className="avatar-wrap" ref={box} style={{ position: "relative" }}>
      <button className="avatar" aria-label={`Account: ${user?.name ?? ""} (${user?.role ?? ""})`} aria-expanded={open} aria-haspopup="true" onClick={() => setOpen(!open)}>{initials}</button>
      {open && (
        <div className="menu glass stack" role="menu">
          <div><b>{user?.name}</b><div className="small muted">Signed in as <span className="chip manual">{user?.role}</span></div></div>
          <p className="small muted">Keyboard: <kbd>Alt</kbd>+<kbd>1</kbd>…<kbd>0</kbd> jumps between tabs.</p>
          <button role="menuitem" onClick={logout}>Sign out</button>
        </div>
      )}
    </div>
  );
}

function ContextStrip() {
  const { run, unit, setUnit } = useRun();
  const d = run?.config?.deal;
  const pol = run?.policy;
  return (
    <div className="context" aria-label="Deal context">
      <b>{run?.facts?.company_name?.value || d?.issuer || "Loading deal…"}</b>
      {d && <span className="chip">{d.board === "sme" ? "SME" : "Mainboard"}</span>}
      {d && <><span className="sep" aria-hidden /><span>as-of <span className="tabular">{d.as_of}</span></span></>}
      {run && <><span className="sep" aria-hidden /><span className="tabular" title="Pipeline run id">{run.run_id}</span></>}
      {run?.proposal?.synthetic && <span className="badge-syn" title="Limits and proposal are synthetic test values">SYNTHETIC LIMITS</span>}
      {pol && <Link className={`chip ${pol.blocked ? "fail" : "pass"}`} href="/deal/policy">{pol.blocked ? "Conclusion blocked" : pol.conclusion}</Link>}
      <span className="right row" style={{ gap: 8 }}>
        <span id="unit-l">Units</span>
        <span className="seg" role="group" aria-labelledby="unit-l">
          {([["crore", "₹ crore"], ["million", "₹ million"]] as const).map(([v, l]) => (
            <button key={v} aria-pressed={unit === v} onClick={() => setUnit(v)}>{l}</button>
          ))}
        </span>
      </span>
    </div>
  );
}

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const { run } = useRun();
  const stage = stageOf(path);
  const n = counts(run);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!e.altKey || e.metaKey || e.ctrlKey || (e.target as HTMLElement)?.closest("input,textarea,select")) return;
      const k = /^Digit(\d)$/.exec(e.code)?.[1]; // e.code: Option+digit types a symbol on macOS, so e.key is unreliable
      const hit = k && TABS.find((t) => t.key === k);
      if (hit) { e.preventDefault(); router.push(hit.href); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [router]);
  const pol = run?.policy;
  return (
    <div className="frame">
      <div className="topwrap">
        <header className="header">
          <div className="header-row">
            <Link href="/" className="wordmark" aria-label="TATHYA home: deal inbox">TATHYA<small lang="hi">तथ्य</small></Link>
            <StageSwitcher path={path} />
            <Avatar />
          </div>
          <nav className="subtabs" aria-label={`${stage.label} tabs`}>
            {stage.tabs.map((t) => (
              <Link key={t.href} href={t.href} aria-current={path === t.href ? "page" : undefined} title={`Alt+${t.key}`}>
                {t.label}
                {t.count && run && n[t.count] > 0 && <span className={"count" + (t.count === "conflicts" || t.count === "policy" ? " warn" : "")} aria-label={`${n[t.count]} open`}>{n[t.count]}</span>}
              </Link>
            ))}
          </nav>
        </header>
      </div>
      <main className="content" id="main" tabIndex={-1}>
        <ContextStrip />
        {pol?.blocked && (
          <div className="blocked" role="alert">
            <b>Conclusion blocked</b>
            <span className="why">{pol.block_reasons.join(" · ")}</span>
            <Link href="/deal/policy" className="right" style={{ color: "var(--fail)" }}>See policy checks →</Link>
          </div>
        )}
        <div key={path} className="page">{children}</div>
      </main>
      <footer className="footer">Prototype, not an official AU Bank product. Outputs are inputs for the IC decision, not investment advice.</footer>
    </div>
  );
}

export function Loading() {
  return <div className="stack" aria-busy="true"><div className="skeleton" style={{ height: 28, width: "40%" }} /><div className="skeleton" style={{ height: 180 }} /><div className="skeleton" style={{ height: 120 }} /></div>;
}

export function ErrorState({ msg }: { msg: string }) {
  return <div className="card" role="alert"><h2>Could not load</h2><p className="muted">{msg}</p><p className="small">Check that the API is running and a pipeline run exists (POST /api/runs).</p></div>;
}

export function PageHead({ eyebrow, title, children, lede }: { eyebrow?: string; title: string; children?: React.ReactNode; lede?: React.ReactNode }) {
  const { run } = useRun();
  return (
    <div className="page-head">
      <div><div className="eyebrow">{eyebrow ?? (run?.facts?.company_name?.value || run?.config?.deal?.issuer || "")}</div><h1>{title}</h1></div>
      {children}
      {lede && <div className="lede"><p>{lede}</p></div>}
    </div>
  );
}
