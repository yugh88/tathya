// One status vocabulary for every screen: fields, calculations, policy checks and the run conclusion.
export const STATUSES = ["PASS", "FAIL", "CONDITIONAL", "MANUAL REVIEW", "BLOCKED", "NOT FOUND", "VERIFIED", "CORRECTED",
  "LOW CONFIDENCE", "CONFLICT", "STALE", "CALCULATED"] as const;
export type Status = (typeof STATUSES)[number];

/** Colour is secondary: the label is always shown. */
export const TONE: Record<Status, string> = {
  PASS: "pass", VERIFIED: "pass", FAIL: "fail", CONFLICT: "fail", CONDITIONAL: "cond", "LOW CONFIDENCE": "cond",
  STALE: "cond", "MANUAL REVIEW": "rev", CORRECTED: "rev", BLOCKED: "blk", "NOT FOUND": "nf", CALCULATED: "outline",
};

export const LEGEND: [Status, string][] = [
  ["VERIFIED", "the value was found verbatim on its cited page"],
  ["CORRECTED", "a person changed the value, with a reason"],
  ["LOW CONFIDENCE", "found, but a person should check it"],
  ["CONFLICT", "two sources disagree; a reviewer picks one"],
  ["NOT FOUND", "not in the documents; never estimated"],
  ["CALCULATED", "computed by the engine from cited inputs"],
  ["STALE", "computed from an earlier version; regenerate"],
  ["PASS", "meets the policy rule"],
  ["FAIL", "breaches a policy rule"],
  ["CONDITIONAL", "meets the rule only with a condition"],
  ["MANUAL REVIEW", "a person must check or decide"],
  ["BLOCKED", "the conclusion is withheld until the reasons are cleared"],
];

const HUMAN = ["correct", "resolve", "mark_na"];
export const LOW_CONFIDENCE = 0.75;

/** A field's status: a person's change is CORRECTED; otherwise what extraction and verification found. */
export function fieldStatus(f: any, conflicted = false): { s: Status; tag?: string } {
  const r = f.review;
  if (r && HUMAN.includes(r.kind)) {
    const what = r.kind === "mark_na" ? "N.A." : r.kind === "resolve" ? "conflict resolved" : "corrected";
    return { s: "CORRECTED", tag: r.version ? `${what} v${r.version}` : what };
  }
  if (f.value === null || f.value === undefined) return { s: "NOT FOUND", tag: f.suggestion ? "model answer queued" : undefined };
  if (conflicted) return { s: "CONFLICT" };
  if (r?.kind === "accept" || f.validation_status === "verified") return { s: "VERIFIED", tag: r?.kind === "accept" ? "confirmed" : undefined };
  return (f.confidence ?? 0) < LOW_CONFIDENCE ? { s: "LOW CONFIDENCE" } : { s: "MANUAL REVIEW" };
}

export function isCorrected(f: any) { return !!f.review && HUMAN.includes(f.review.kind); }
export function needsReview(f: any) {
  const s = fieldStatus(f).s;
  return s === "LOW CONFIDENCE" || s === "MANUAL REVIEW" || s === "CONFLICT";
}

export function metricStatus(m: any, stale: string[]): Status {
  if (stale.includes(m.metric_id)) return "STALE";
  if (m.exception_status === "ok") return "CALCULATED";
  if (m.exception_status === "missing_input") return "NOT FOUND";
  return "MANUAL REVIEW";
}

export function policyStatus(t: any, stale: string[]): Status {
  if (stale.includes(t.rule_id)) return "STALE";
  return ({ PASS: "PASS", FAIL: "FAIL", CONDITIONAL: "CONDITIONAL", MANUAL_REVIEW: "MANUAL REVIEW", BLOCKED: "BLOCKED" } as Record<string, Status>)[t.status] || "MANUAL REVIEW";
}
