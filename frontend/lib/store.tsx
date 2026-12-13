// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"use client";
/** One source of truth per run: every screen reads the run, its summary and its lists from this query cache, keyed by
 *  run ID + version. A change goes to the server, which creates the new version and says what is now stale; the cache
 *  for that run is then refetched, so every screen (and the rail) shows the same version and the same STALE items. */
import { keepPreviousData, QueryClient, QueryClientProvider, useMutation, useQuery, useQueryClient,
  type QueryClient as QC } from "@tanstack/react-query";
import { useState } from "react";
import { api, rq } from "./api";

export type Ver = number | null; // null = current

export const keys = {
  runs: () => ["runs"] as const,
  run: (id: string, v: Ver) => ["run", id, v ?? "cur"] as const,
  summary: (id: string, v: Ver) => ["summary", id, v ?? "cur"] as const,
  exceptions: (id: string, v: Ver) => ["exceptions", id, v ?? "cur"] as const,
  documents: (id: string) => ["documents", id] as const,
  snapshots: (id: string) => ["snapshots", id] as const,
  note: (id: string, v: Ver) => ["note", id, v ?? "cur"] as const,
  outputs: (id: string) => ["outputs", id] as const,
  audit: (id: string) => ["audit", id] as const,
  actions: (id: string) => ["actions", id] as const,
};

const fetchers = {
  run: (id: string, v: Ver) => api(rq("/api/run", id, v)),
  summary: (id: string, v: Ver) => api(rq("/api/summary", id, v)),
  exceptions: (id: string, v: Ver) => api(rq("/api/exceptions", id, v)),
  documents: (id: string) => api(rq("/api/documents", id)),
  snapshots: (id: string) => api(rq("/api/snapshots", id)),
  note: (id: string, v: Ver) => api(rq("/api/note", id, v)),
  outputs: (id: string) => api(rq("/api/outputs", id)),
  audit: (id: string) => api(rq("/api/audit?limit=2000", id)),
  actions: (id: string) => api(rq("/api/actions", id)),
};

export function QueryProvider({ children }: { children: React.ReactNode }) {
  const [client] = useState(() => new QueryClient({
    defaultOptions: { queries: { staleTime: 30_000, gcTime: 10 * 60_000, refetchOnWindowFocus: false, retry: 1,
                                 placeholderData: keepPreviousData } },
  }));
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

export const useRuns = () => useQuery({ queryKey: keys.runs(), queryFn: () => api("/api/runs"), staleTime: 15_000,
                                        refetchInterval: (q) => ((q.state.data as any[])?.some((d) => d.status === "Extracting") ? 2000 : false) });
export const useRunQuery = (id: string, v: Ver) => useQuery({ queryKey: keys.run(id, v), queryFn: () => fetchers.run(id, v) });
export const useSummary = (id: string, v: Ver) => useQuery({ queryKey: keys.summary(id, v), queryFn: () => fetchers.summary(id, v) });
export const useExceptions = (id: string, v: Ver) => useQuery({ queryKey: keys.exceptions(id, v), queryFn: () => fetchers.exceptions(id, v) });
export const useDocuments = (id: string) => useQuery({ queryKey: keys.documents(id), queryFn: () => fetchers.documents(id) });
export const useSnapshots = (id: string) => useQuery({ queryKey: keys.snapshots(id), queryFn: () => fetchers.snapshots(id) });
export const useActions = (id: string) => useQuery({ queryKey: keys.actions(id), queryFn: () => fetchers.actions(id) });
export const useNote = (id: string, v: Ver) => useQuery({ queryKey: keys.note(id, v), queryFn: () => fetchers.note(id, v) });
export const useOutputs = (id: string) => useQuery({ queryKey: keys.outputs(id), queryFn: () => fetchers.outputs(id) });
export const useAudit = (id: string) => useQuery({ queryKey: keys.audit(id), queryFn: () => fetchers.audit(id) });

/** Warm the data a stage needs (rail hover, row focus): the route change then renders from cache. */
export function prefetchStage(qc: QC, id: string, v: Ver, stage: string) {
  const p = (key: readonly unknown[], fn: () => Promise<unknown>) => qc.prefetchQuery({ queryKey: key, queryFn: fn, staleTime: 30_000 });
  p(keys.run(id, v), () => fetchers.run(id, v));
  p(keys.summary(id, v), () => fetchers.summary(id, v));
  if (stage === "/exceptions") p(keys.exceptions(id, v), () => fetchers.exceptions(id, v));
  if (stage === "/documents") { p(keys.documents(id), () => fetchers.documents(id)); p(keys.snapshots(id), () => fetchers.snapshots(id)); }
  if (stage === "/outputs") { p(keys.note(id, v), () => fetchers.note(id, v)); p(keys.outputs(id), () => fetchers.outputs(id)); }
  if (stage === "/audit") p(keys.audit(id), () => fetchers.audit(id));
}

/** Refetch everything that belongs to one run (all versions), plus the deals list. */
export function invalidateRun(qc: QC, id: string) {
  qc.invalidateQueries({ predicate: (q) => q.queryKey[1] === id || q.queryKey[0] === "runs" });
}

export type Impact = { fields: string[]; metrics: string[]; rules: string[]; note_sections: string[]; working_tabs: string[] };
export type ChangeResult = { version: number; impact: Impact; stale: Impact; [k: string]: unknown };

type FieldAction =
  | { kind: "correct"; field: string; value: string; reason: string }
  | { kind: "na"; field: string; reason: string }
  | { kind: "accept"; field: string }
  | { kind: "resolve"; exc: string; field: string; value: string; reason: string }
  | { kind: "comment"; subject: string; text: string };

function request(id: string, a: FieldAction): Promise<any> {
  switch (a.kind) {
    case "correct": return api(rq(`/api/facts/${encodeURIComponent(a.field)}/correct`, id), { method: "POST", json: { value: a.value, reason: a.reason } });
    case "na": return api(rq(`/api/facts/${encodeURIComponent(a.field)}/na`, id), { method: "POST", json: { reason: a.reason } });
    case "accept": return api(rq(`/api/facts/${encodeURIComponent(a.field)}/accept`, id), { method: "POST" });
    case "resolve": return api(rq(`/api/exceptions/${encodeURIComponent(a.exc)}/resolve`, id), { method: "POST", json: { field_id: a.field, value: a.value, reason: a.reason } });
    case "comment": return api(rq("/api/comments", id), { method: "POST", json: { subject: a.subject, text: a.text } });
  }
}

/** A reviewer action with an optimistic update (the row changes at once) and rollback if the server refuses it. */
export function useAction(id: string, onDone?: (r: any, a: FieldAction) => void, onError?: (msg: string) => void) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: FieldAction) => request(id, a),
    onMutate: async (a) => {
      const key = keys.run(id, null);
      await qc.cancelQueries({ queryKey: key });
      const prev = qc.getQueryData<any>(key);
      if (prev && a.kind !== "comment") {
        const next = structuredClone(prev);
        const f = next.facts?.[a.field];
        if (f) {
          if (a.kind === "correct") { f.value = a.value; f.review = { kind: "correct", reason: a.reason, pending: true }; }
          if (a.kind === "na") { f.value = "N.A."; f.review = { kind: "mark_na", reason: a.reason, pending: true }; }
          if (a.kind === "accept") f.review = { kind: "accept", pending: true };
          if (a.kind === "resolve") { f.value = a.value; f.review = { kind: "resolve", reason: a.reason, pending: true }; }
        }
        if (a.kind === "resolve") next.exceptions = next.exceptions?.map((e: any) => (e.exc_id === a.exc ? { ...e, status: "resolved" } : e));
        qc.setQueryData(key, next);
      }
      return { prev };
    },
    onError: (e: any, _a, ctx) => {
      if (ctx?.prev) qc.setQueryData(keys.run(id, null), ctx.prev);
      onError?.(e?.message || "the change was not saved");
    },
    onSuccess: (r, a) => onDone?.(r, a),
    onSettled: () => invalidateRun(qc, id),
  });
}
