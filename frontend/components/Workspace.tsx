"use client";
import { useState } from "react";
import { api, rq } from "@/lib/api";
import { useRun } from "./RunContext";
import { useSession } from "./Session";
import { Banner } from "./ui";

/** Regenerate: recompute calculations and policy checks for the current version, then rebuild the outputs from it. */
export function useRegenerate() {
  const { runId, refresh } = useRun();
  const { toast, user } = useSession();
  const [busy, setBusy] = useState(false);
  const can = !!user && user.role !== "auditor";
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

/** The STALE banner for one stage, with Regenerate: shows exactly what the server reports as stale. */
export function StalePrompt({ kind }: { kind: "calculations" | "policy" | "outputs" }) {
  const { run, view } = useRun();
  const { go, busy, can } = useRegenerate();
  const st = run?.state;
  if (!st || !st.stale[kind] || view) return null;
  const what = kind === "outputs"
    ? `The files were built from ${st.outputs_version ? `version ${st.outputs_version}` : "an unversioned build"}; the run is at version ${st.version}.`
    : `${kind === "calculations" ? `${st.stale.metrics.length} calculation(s)` : `${st.stale.rules.length} policy check(s)`} use a field changed since version ${st.derived_version} (${st.stale.changed_fields.join(", ")}).`;
  return (
    <Banner kind="stale" action={<button className="btn primary sm" onClick={go} disabled={busy || !can} title={can ? undefined : "Read-only role"}>{busy ? "Regenerating…" : "Regenerate"}</button>}>
      <span className="chip cond">STALE</span> {what}
    </Banner>
  );
}
