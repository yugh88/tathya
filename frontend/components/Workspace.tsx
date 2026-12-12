"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, logout, rq } from "@/lib/api";
import { needsReview } from "@/lib/status";
import { useRun } from "./RunContext";
import { useSession } from "./Session";
import { Banner, Legend } from "./ui";

export const SECTIONS = [
  { path: "", label: "Overview", key: "1" },
  { path: "/evidence", label: "Evidence & Extraction", key: "2" },
  { path: "/calculations", label: "Calculations", key: "3" },
  { path: "/policy", label: "Policy Checks", key: "4" },
  { path: "/outputs", label: "Outputs", key: "5" },
  { path: "/audit", label: "Audit & History", key: "6" },
];

export function Avatar() {
  const { user } = useSession();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const out = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", out); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", out); document.removeEventListener("keydown", esc); };
  }, [open]);
  return (
    <div className="avatar-wrap" ref={box}>
      <button className="who" aria-expanded={open} aria-haspopup="true" onClick={() => setOpen(!open)}>
        <span className="avatar" aria-hidden>{(user?.name || "?").slice(0, 2).toUpperCase()}</span>
        <span className="sr-only">Account menu: {user?.name}, </span><span className="who-role">{user?.role}</span>
      </button>
      {open && (
        <div className="menu glass stack" role="menu">
          <div><b>{user?.name}</b><div className="small muted">Signed in as {user?.role}</div></div>
          <p className="small muted">Keyboard: <kbd>Alt</kbd>+<kbd>1</kbd>…<kbd>6</kbd> moves between sections.</p>
          <button role="menuitem" onClick={logout}>Sign out</button>
        </div>
      )}
    </div>
  );
}

export function Footer({ runId, version }: { runId?: string; version?: number }) {
  const { health } = useSession();
  return (
    <footer className="footer">
      <span className="env-badge" title="Where this instance runs and what data it may hold">
        {health.environment || "…"} · {health.data || "public + synthetic data only"}
      </span>
      <span>TATHYA {health.api_version ? `v${health.api_version}` : ""}</span>
      {runId && <span className="tabular">Run {runId}{version ? ` · version ${version}` : ""}</span>}
      <span className="muted">Prototype, not an official AU Bank product. Outputs are inputs for the IC decision, not investment advice.</span>
    </footer>
  );
}

/** Regenerate: recompute calculations and policy checks for the current version, then rebuild the outputs from it. */
export function useRegenerate() {
  const { runId, refresh } = useRun();
  const { toast, user } = useSession();
  const [busy, setBusy] = useState(false);
  const can = user?.role !== "auditor";
  const go = async () => {
    setBusy(true);
    try {
      const r = await api(rq("/api/regenerate", runId), { method: "POST" });
      toast(`Version ${r.version}: calculations, policy checks and ${r.files.length} output files regenerated`);
      await refresh();
    } catch (e: any) { toast(e.message); } finally { setBusy(false); }
  };
  return { go, busy, can };
}

export function StalePrompt({ kind }: { kind: "calculations" | "policy" | "outputs" }) {
  const { run, view } = useRun();
  const { go, busy, can } = useRegenerate();
  const st = run?.state;
  if (!st || !st.stale[kind] || view) return null;
  const what = kind === "outputs"
    ? `The files were built from ${st.outputs_version ? `version ${st.outputs_version}` : "an unversioned build"}; the run is at version ${st.version}.`
    : `${kind === "calculations" ? `${st.stale.metrics.length} calculation(s)` : `${st.stale.rules.length} policy check(s)`} use a field changed since version ${st.derived_version} (${st.stale.changed_fields.join(", ")}).`;
  return (
    <Banner kind="stale" action={<button className="primary" onClick={go} disabled={busy || !can} title={can ? undefined : "Auditor is read-only"}>{busy ? "Regenerating…" : "Regenerate"}</button>}>
      <b>STALE</b> {what} Regenerate recomputes calculations and policy checks with the engine and rebuilds the outputs at version {st.version}.
    </Banner>
  );
}

function RailBadge({ path }: { path: string }) {
  const { run } = useRun();
  if (!run) return null;
  const st = run.state;
  if (path === "/evidence") {
    const n = (Object.values(run.facts) as any[]).filter((f) => needsReview(f)).length;
    return n ? <span className="count" aria-label={`${n} to review`}>{n}</span> : null;
  }
  if (path === "/calculations" && st.stale.calculations) return <span className="chip st stale mini">STALE</span>;
  if (path === "/policy") return st.stale.policy ? <span className="chip st stale mini">STALE</span>
    : run.policy.blocked ? <span className="chip st blocked mini">BLOCKED</span> : null;
  if (path === "/outputs") return st.stale.outputs ? <span className="chip st stale mini">STALE</span>
    : st.approval ? <span className="chip st pass mini">approved</span> : null;
  if (path === "/audit") return <span className="count">v{st.current_version}</span>;
  return null;
}

export function WorkspaceShell({ children }: { children: React.ReactNode }) {
  const { run, runId, href, view, setView } = useRun();
  const { unit, setUnit } = useSession();
  const path = usePathname();
  const router = useRouter();
  const here = path.replace(`/run/${runId}`, "") || "";
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!e.altKey || e.metaKey || e.ctrlKey || (e.target as HTMLElement)?.closest("input,textarea,select")) return;
      const k = /^Digit(\d)$/.exec(e.code)?.[1];
      const hit = SECTIONS.find((s) => s.key === k);
      if (hit) { e.preventDefault(); router.push(href(hit.path)); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [router, href]);
  const d = run?.config?.deal;
  const st = run?.state;
  return (
    <div className="frame">
      <header className="topbar glass">
        <Link href="/" className="wordmark">TATHYA<small lang="hi">तथ्य</small><span className="sr-only">: all IPO workspaces</span></Link>
        <div className="run-id" aria-label="Workspace">
          <b>{run?.facts?.company_name?.value || d?.issuer || "Loading…"}</b>
          {d && <span className="chip">{d.board === "sme" ? "SME" : "Mainboard"}</span>}
          {d && <span className="muted small">as-of <span className="tabular">{d.as_of}</span></span>}
          <span className="muted small tabular">{runId}</span>
          {st && <span className={`chip ${st.viewing_old ? "cond" : "manual"}`} title="Version on screen">version {st.version}{st.viewing_old ? ` of ${st.current_version}` : ""}</span>}
          {run?.proposal?.synthetic && <span className="badge-syn" title="Limits and proposal are synthetic test values">SYNTHETIC LIMITS</span>}
        </div>
        <span className="seg right" role="group" aria-label="Money units">
          {([["crore", "₹ cr"], ["million", "₹ mn"]] as const).map(([v, l]) => (
            <button key={v} aria-pressed={unit === v} onClick={() => setUnit(v)}>{l}</button>
          ))}
        </span>
        <Avatar />
      </header>
      <div className="ws">
        <nav className="ws-rail card" aria-label="Workspace sections">
          <Link href={href("/start")} className={"start" + (here === "/start" ? " on" : "")} aria-current={here === "/start" ? "page" : undefined}>
            <span className="n">▶</span><span>Start here</span>
          </Link>
          <ol>
            {SECTIONS.map((s, i) => (
              <li key={s.path}>
                <Link href={href(s.path)} aria-current={here === s.path ? "page" : undefined} title={`Alt+${s.key}`}>
                  <span className="n tabular">{i + 1}</span><span className="nm">{s.label}</span><RailBadge path={s.path} />
                </Link>
              </li>
            ))}
          </ol>
          <Legend compact />
        </nav>
        <main className="ws-main" id="main" tabIndex={-1}>
          {st?.viewing_old && (
            <Banner kind="old" action={<button className="primary" onClick={() => setView(null)}>Back to version {st.current_version}</button>}>
              <b>Viewing version {st.version} (current is {st.current_version}).</b> Every section shows version {st.version}: values,
              calculations{st.derived_version < st.version ? ` (as last computed at version ${st.derived_version})` : ""} and policy checks. Actions apply to the current version only.
            </Banner>
          )}
          {view && !st && <div className="skeleton" style={{ height: 40 }} />}
          <div key={path + (st?.version ?? "")} className="page">{children}</div>
        </main>
      </div>
      <Footer runId={runId} version={st?.version} />
    </div>
  );
}
