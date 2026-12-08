"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { logout } from "@/lib/api";
import { useRun } from "./RunContext";

const NAV = [
  ["/", "Deal inbox", "1"], ["/deal/ingest", "Ingestion", "2"], ["/deal/evidence", "Evidence workspace", "3"],
  ["/deal/conflicts", "Conflicts", "4"], ["/deal/calculations", "Calculations", "5"], ["/deal/policy", "Policy compliance", "6"],
  ["/deal/note", "IC note builder", "7"], ["/deal/exceptions", "Exceptions", "8"], ["/deal/audit", "Versions & audit", "9"],
  ["/deal/productivity", "Productivity", "0"],
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { run, user, unit, setUnit } = useRun();
  const [theme, setTheme] = useState("light");
  useEffect(() => {
    const t = localStorage.getItem("tathya.theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    setTheme(t); document.documentElement.dataset.theme = t;
  }, []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!e.altKey || (e.target as HTMLElement)?.closest("input,textarea,select")) return;
      const hit = NAV.find((n) => n[2] === e.key);
      if (hit) { e.preventDefault(); window.location.href = hit[0]; }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const toggle = () => { const t = theme === "light" ? "dark" : "light"; setTheme(t); localStorage.setItem("tathya.theme", t); document.documentElement.dataset.theme = t; };
  const pol = run?.policy;
  return (
    <div className="shell">
      <aside className="side" aria-label="Main navigation">
        <div className="brand">TATHYA<small>तथ्य · every number has a page</small></div>
        <nav className="nav">
          {NAV.map(([href, label, k]) => (
            <Link key={href} href={href} className={path === href ? "active" : ""} aria-current={path === href ? "page" : undefined}>
              {label}<span className="k" aria-hidden>Alt+{k}</span>
            </Link>
          ))}
        </nav>
        <div className="proto">Prototype – not an official AU Bank product. Outputs are inputs for IC decision, not investment advice.</div>
      </aside>
      <div className="main">
        <header className="top">
          <div>
            <b>{run?.facts?.company_name?.value || "—"}</b>
            <span className="muted small"> · {run?.config?.deal?.id} · as-of {run?.config?.deal?.as_of} · run {run?.run_id}</span>
          </div>
          {run?.proposal?.synthetic && <span className="badge-syn" title="Limits and proposal are synthetic test values">SYNTHETIC LIMITS</span>}
          {pol && <span className={`chip solid ${pol.blocked ? "fail" : "pass"}`}>{pol.conclusion}</span>}
          <div className="right row">
            <label className="small muted" htmlFor="unit">Units</label>
            <select id="unit" value={unit} onChange={(e) => setUnit(e.target.value as any)} aria-label="Number format">
              <option value="crore">₹ crore (Indian)</option><option value="million">₹ million</option>
            </select>
            <button onClick={toggle} aria-label="Toggle dark mode">{theme === "light" ? "Dark" : "Light"}</button>
            <span className="small">{user?.name} <span className="chip muted">{user?.role}</span></span>
            <button onClick={logout}>Sign out</button>
          </div>
        </header>
        <main className="content" id="main">
          {pol?.blocked && (
            <div className="banner" role="alert">
              <b>CONCLUSION BLOCKED</b>
              <span>{pol.block_reasons.join(" · ")}</span>
            </div>
          )}
          {children}
        </main>
      </div>
    </div>
  );
}

export function Loading() {
  return <div className="stack" aria-busy="true"><div className="skeleton" style={{ height: 28, width: "40%" }} /><div className="skeleton" style={{ height: 180 }} /><div className="skeleton" style={{ height: 120 }} /></div>;
}

export function ErrorState({ msg }: { msg: string }) {
  return <div className="card" role="alert"><h2>Could not load</h2><p className="muted">{msg}</p><p className="small">Check that the API is running and a pipeline run exists (POST /api/runs).</p></div>;
}
