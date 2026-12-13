// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
import { useState } from "react";
import { api, rq } from "@/lib/api";
import { useRun } from "./RunContext";
import { useSession } from "./Session";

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
