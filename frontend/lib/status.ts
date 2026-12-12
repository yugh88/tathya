// One status vocabulary for every screen: fields, calculations, policy checks and the run conclusion.
export type Status = "PASS" | "FAIL" | "CONDITIONAL" | "MANUAL REVIEW" | "BLOCKED" | "NOT FOUND" | "STALE";

export const LEGEND: [Status, string][] = [
  ["PASS", "verified on its page, computed from verified inputs, or meets the rule"],
  ["FAIL", "breaches a policy rule"],
  ["CONDITIONAL", "meets the rule only with a condition"],
  ["MANUAL REVIEW", "a person must check or decide"],
  ["BLOCKED", "the conclusion is withheld until the reasons are cleared"],
  ["NOT FOUND", "not in the documents; never estimated"],
  ["STALE", "computed from an earlier version; regenerate"],
];

export const TONE: Record<Status, string> = {
  PASS: "pass", FAIL: "fail", CONDITIONAL: "cond", "MANUAL REVIEW": "manual", BLOCKED: "blocked", "NOT FOUND": "nf", STALE: "stale",
};

const HUMAN = ["correct", "resolve", "mark_na"];

/** A field: PASS once verified on its page or accepted by a person; a person's own value stays MANUAL REVIEW until an
 *  approver approves the version it belongs to (maker-checker). */
export function fieldStatus(f: any, approved: boolean): { s: Status; tag?: string } {
  const r = f.review;
  if (r && HUMAN.includes(r.kind)) {
    const what = r.kind === "mark_na" ? "N.A." : r.kind === "resolve" ? "conflict resolved" : "corrected";
    return approved ? { s: "PASS", tag: `${what} v${r.version} · approved` } : { s: "MANUAL REVIEW", tag: `${what} v${r.version} · awaiting approval` };
  }
  if (f.value === null || f.value === undefined) return { s: "NOT FOUND", tag: f.suggestion ? "model answer queued" : undefined };
  if (r?.kind === "accept") return { s: "PASS", tag: "accepted" };
  return f.validation_status === "verified" ? { s: "PASS" } : { s: "MANUAL REVIEW" };
}

export function isCorrected(f: any) { return !!f.review && HUMAN.includes(f.review.kind); }
export function needsReview(f: any) { return fieldStatus(f, false).s === "MANUAL REVIEW" && !isCorrected(f); }

export function metricStatus(m: any, stale: string[]): Status {
  if (stale.includes(m.metric_id)) return "STALE";
  if (m.exception_status === "ok") return "PASS";
  if (m.exception_status === "missing_input") return "NOT FOUND";
  return "MANUAL REVIEW";
}

export function policyStatus(t: any, stale: string[]): Status {
  if (stale.includes(t.rule_id)) return "STALE";
  return ({ PASS: "PASS", FAIL: "FAIL", CONDITIONAL: "CONDITIONAL", MANUAL_REVIEW: "MANUAL REVIEW" } as Record<string, Status>)[t.status] || "MANUAL REVIEW";
}
