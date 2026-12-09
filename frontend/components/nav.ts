// Five stages, each with real routes as sub-tabs. Alt+1..0 follows this visual order.
export type Tab = { href: string; label: string; key: string; count?: "fields" | "conflicts" | "exceptions" | "policy" };
export type Stage = { id: string; label: string; tabs: Tab[] };

export const STAGES: Stage[] = [
  { id: "intake", label: "Intake", tabs: [{ href: "/", label: "Deal inbox", key: "1" }, { href: "/deal/ingest", label: "Ingestion", key: "2" }] },
  { id: "evidence", label: "Evidence", tabs: [
    { href: "/deal/evidence", label: "Fields", key: "3", count: "fields" },
    { href: "/deal/conflicts", label: "Conflicts", key: "4", count: "conflicts" },
    { href: "/deal/exceptions", label: "Exceptions", key: "5", count: "exceptions" }] },
  { id: "analysis", label: "Analysis", tabs: [
    { href: "/deal/calculations", label: "Calculations", key: "6" },
    { href: "/deal/policy", label: "Policy compliance", key: "7", count: "policy" }] },
  { id: "output", label: "Output", tabs: [{ href: "/deal/note", label: "IC note builder", key: "8" }] },
  { id: "govern", label: "Govern", tabs: [{ href: "/deal/audit", label: "Versions & audit", key: "9" }, { href: "/deal/productivity", label: "Productivity", key: "0" }] },
];
export const TABS = STAGES.flatMap((s) => s.tabs.map((t) => ({ ...t, stage: s.id })));
export const stageOf = (path: string) => STAGES.find((s) => s.tabs.some((t) => t.href === path)) || STAGES[0];

export const CONFLICT_TYPES = ["conflicting_values", "stale_market_data", "low_confidence"];
export const ATTENTION = ["needs_review", "not_found", "conflict", "rejected"];

/** Where an exception is resolved: the exact item, not just the page. */
export function excTarget(e: any, run: any): string {
  if (CONFLICT_TYPES.includes(e.type)) return `/deal/conflicts#${e.exc_id}`;
  if (e.type?.startsWith("policy")) return "/deal/policy";
  if (run?.metrics?.some((m: any) => m.metric_id === e.subject)) return `/deal/calculations?m=${encodeURIComponent(e.subject)}`;
  if (run?.facts?.[e.subject]) return `/deal/evidence?f=${encodeURIComponent(e.subject)}`;
  return "/deal/exceptions";
}

/** A policy or metric input: its calculation if computed, else the cited field. */
export function inputTarget(id: string, run: any): string | null {
  if (run?.metrics?.some((m: any) => m.metric_id === id)) return `/deal/calculations?m=${encodeURIComponent(id)}`;
  if (run?.facts?.[id]) return `/deal/evidence?f=${encodeURIComponent(id)}`;
  return null;
}
