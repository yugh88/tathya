// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Frame } from "@/components/Frame";
import { Pipeline } from "@/components/Pipeline";
import { useSession } from "@/components/Session";
import { Card, ErrorState, Loading, PageHead, ShowMore } from "@/components/ui";
import { api } from "@/lib/api";
import { TONE } from "@/lib/status";

export default function Workspaces() {
  const { user } = useSession();
  const [ws, setWs] = useState<any[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api("/api/runs").then(setWs).catch((e) => setErr(e.message)); }, []);
  const canAnalyse = user?.role === "analyst" || user?.role === "reviewer";
  const purpose: Record<string, string> = {
    analyst: "Open a deal to check its values, or analyse a new RHP.",
    reviewer: "Open a deal to resolve its exceptions and review the IC note.",
    approver: "Open a deal to approve its IC note.",
    auditor: "Open a deal to inspect its audit trail (read-only).",
  };
  return (
    <Frame>
      <div className="stack">
        <PageHead title={`Hello, ${user?.name || user?.user || ""}`.trim()} purpose={purpose[user?.role || ""] || "Open a deal."}>
          {canAnalyse && <Link className="btn primary" href="/analyse">Analyse a new RHP</Link>}
        </PageHead>
        <Pipeline />
        {err ? <ErrorState msg={err} /> : !ws ? <Loading /> : (
          <Card title="Deals" purpose="newest run of each" flush>
            <table>
              <thead><tr><th>Issuer</th><th>Board</th><th className="num">Fields found</th><th>Policy</th><th>Version</th><th>Run</th><th /></tr></thead>
              <tbody>
                <ShowMore items={ws} cols={7} label="more workspaces" render={(w) => (
                  <tr key={w.run_id}>
                    <td><b><Link href={`/run/${w.run_id}`}>{w.issuer}</Link></b><div className="small muted">{w.deal_id} · as-of {w.as_of}{w.origin === "analysis" ? " · uploaded RHP" : ""}</div></td>
                    <td>{w.board === "sme" ? "SME" : "Mainboard"}</td>
                    <td className="num tabular">{w.found} of {w.fields}</td>
                    <td>{w.conclusion && <span className={`chip st ${w.conclusion === "BLOCKED" ? TONE.BLOCKED : TONE["MANUAL REVIEW"]}`}>{w.conclusion === "BLOCKED" ? "BLOCKED" : w.conclusion}</span>}</td>
                    <td className="tabular">v{w.version}{w.approved && <span className="chip st pass mini" style={{ marginLeft: 6 }}>approved</span>}</td>
                    <td className="small muted tabular">{w.run_id}{w.earlier_count > 0 && <div>{w.earlier_count} earlier run{w.earlier_count > 1 ? "s" : ""}</div>}</td>
                    <td><Link className="btn" href={`/run/${w.run_id}`} aria-label={`Open the ${w.issuer} workspace`}>Open</Link></td>
                  </tr>
                )} />
              </tbody>
            </table>
          </Card>
        )}
      </div>
    </Frame>
  );
}
