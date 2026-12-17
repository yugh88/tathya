// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, rq } from "@/lib/api";

export const dur = (s: number) => {
  if (s < 60) return `${s.toFixed(s < 10 ? 1 : 0)} s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  return h < 48 ? `${h} h ${m % 60} min` : `${Math.floor(h / 24)} d ${h % 24} h`;
};

const STAGE_NAME: Record<string, string> = { evidence: "Evidence", exceptions: "Exceptions", analysis: "Analysis", review: "Review" };

/** Time to IC-ready (DECISIONS 54), from the server's records: upload to the first approval of the current version.
 *  While running, the elapsed figure ticks locally between refreshes. */
export function DealClock({ runId }: { runId: string }) {
  const q = useQuery({ queryKey: ["clock", runId], queryFn: () => api(rq("/api/clock", runId)), refetchInterval: 60_000 });
  const [now, setNow] = useState(() => Date.now());
  const c: any = q.data;
  useEffect(() => {
    if (c?.state !== "running") return;
    const t = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(t);
  }, [c?.state]);
  if (!c) return null;
  const elapsed = c.state === "running" ? Math.max(c.elapsed_seconds, (now - Date.parse(c.started_at)) / 1000) : c.elapsed_seconds;
  return (
    <section className="card" aria-labelledby="clk-h" data-testid="deal-clock">
      <div className="card-h">
        <h2 id="clk-h">Time to IC-ready</h2>
        <span className="sub">{c.state === "ic_ready" ? `approved ${new Date(c.ic_ready_at).toLocaleString()}` : "running until the approval"}</span>
      </div>
      <div className="card-b">
        <div className="grid g4">
          <div><div className="xs muted">Elapsed (wall clock)</div><b className="num">{dur(elapsed)}</b></div>
          <div><div className="xs muted">Machine (read, verify, compute, draft)</div><b className="num">{dur(c.machine_seconds)}</b></div>
          <div><div className="xs muted">Active review</div><b className="num">{dur(c.review_active_seconds)}</b></div>
          <div><div className="xs muted">Review actions</div><b className="num">{c.human_stages.reduce((a: number, s: any) => a + s.actions, 0)}</b></div>
        </div>
        <table className="small" style={{ marginTop: 12 }}>
          <caption className="sr-only">Active review time per stage</caption>
          <thead><tr><th>Stage</th><th className="num">Actions</th><th className="num">Active time</th></tr></thead>
          <tbody>
            {c.human_stages.map((s: any) => (
              <tr key={s.stage}><td>{STAGE_NAME[s.stage] || s.stage}</td><td className="num">{s.actions}</td><td className="num">{s.actions ? dur(s.active_seconds) : "—"}</td></tr>
            ))}
          </tbody>
        </table>
        <p className="xs muted" style={{ marginTop: 8 }}>{c.note}.</p>
      </div>
    </section>
  );
}
