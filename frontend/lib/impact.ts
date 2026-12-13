// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
import type { ChangeResult } from "./store";

/** Metrics that use a field, directly or through another metric. */
export function usedBy(run: any, fid: string): any[] {
  const out = new Map<string, any>();
  let frontier = new Set([fid]);
  while (frontier.size) {
    const next = new Set<string>();
    for (const m of run.metrics) {
      if (out.has(m.metric_id)) continue;
      if ((m.inputs || []).some((i: any) => frontier.has(i.field_id))) { out.set(m.metric_id, m); next.add(m.metric_id); }
    }
    frontier = next;
  }
  return [...out.values()];
}

export function summariseImpact(r: ChangeResult): string {
  const s = r.stale || r.impact;
  if (!s) return `Saved as version ${r.version}.`;
  const parts = [[s.metrics.length, "calculation"], [s.rules.length, "policy check"], [s.note_sections.length, "note section"], [s.working_tabs.length, "Working tab"]]
    .filter(([n]) => n).map(([n, w]) => `${n} ${w}${n === 1 ? "" : "s"}`);
  return `Version ${r.version} saved.${parts.length ? ` STALE until regenerated: ${parts.join(", ")}.` : ""}`;
}

