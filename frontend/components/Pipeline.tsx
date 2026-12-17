// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { api } from "@/lib/api";
import { issuerName } from "@/lib/format";
import { dur } from "./DealClock";
import { ErrorState, Loading } from "./ui";

const LABEL: Record<string, string> = {
  queued: "Queued", extracting: "Reading", documents: "Documents", evidence: "Evidence", exceptions: "Exceptions",
  analysis: "Analysis", policy: "Policy", outputs: "Outputs", review: "Approval", ic_ready: "IC-ready",
};

/** Deal pipeline (brief 7.2): every deal in the column of the first stage it has not finished, with its IC-ready clock. */
export function Pipeline() {
  const q = useQuery({ queryKey: ["pipeline"], queryFn: () => api("/api/pipeline"), refetchInterval: 15_000 });
  if (q.error) return <ErrorState msg={(q.error as Error).message} />;
  if (!q.data) return <Loading rows={3} />;
  const { stages, deals } = q.data as { stages: string[]; deals: any[] };
  const used = stages.filter((s) => deals.some((d) => d.stage === s));
  return (
    <section className="card" aria-labelledby="pipe-h" data-testid="pipeline">
      <div className="card-h">
        <h2 id="pipe-h">Deal pipeline</h2>
        <span className="sub">{deals.length} deals · each in the first stage it has not finished · refreshes every 15 s</span>
      </div>
      <div className="card-b pipe" style={{ gridTemplateColumns: `repeat(${Math.max(used.length, 1)}, minmax(150px, 1fr))` }}>
        {used.map((s) => (
          <div key={s} className="pipe-col" role="group" aria-label={`${LABEL[s] || s}: ${deals.filter((d) => d.stage === s).length} deals`}>
            <h3 className="xs muted">{LABEL[s] || s} <span className="num">({deals.filter((d) => d.stage === s).length})</span></h3>
            {deals.filter((d) => d.stage === s).map((d) => {
              const body = (
                <>
                  <b className="ellipsis">{issuerName(d.issuer)}</b>
                  <span className="xs muted">{d.board === "sme" ? "SME" : "Mainboard"}{d.version ? ` · v${d.version}` : ""}</span>
                  {d.clock && <span className="xs num">{d.clock.state === "ic_ready" ? "IC-ready in " : "running "}{dur(d.clock.elapsed_seconds)}</span>}
                  {d.open_exceptions > 0 && <span className="xs warn">{d.open_exceptions} open exceptions</span>}
                </>
              );
              return d.run_id
                ? <Link key={d.run_id} href={`/run/${d.run_id}`} className="pipe-card">{body}</Link>
                : <div key={d.job_id} className="pipe-card">{body}</div>;
            })}
          </div>
        ))}
      </div>
    </section>
  );
}
