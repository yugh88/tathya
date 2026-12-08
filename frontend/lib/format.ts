// Display-only formatting. All arithmetic happens in the backend Decimal engine; these helpers only scale for display.
export type UnitMode = "crore" | "million";

export function indian(n: number, digits = 2): string {
  return n.toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtFact(value: any, unit: string | null | undefined, mode: UnitMode): string {
  if (value === null || value === undefined) return "NOT FOUND";
  if (value === "N.A.") return "N.A.";
  const n = Number(value);
  if (unit === "INR" && Number.isFinite(n)) {
    if (Math.abs(n) < 1e6) return (n < 0 ? "−₹" : "₹") + indian(Math.abs(n), 0);
    return mode === "crore"
      ? (n < 0 ? "−₹" : "₹") + indian(Math.abs(n) / 1e7) + " cr"
      : (n < 0 ? "−₹" : "₹") + Math.abs(n / 1e6).toLocaleString("en-IN", { maximumFractionDigits: 2, minimumFractionDigits: 2 }) + " mn";
  }
  if (unit === "shares" && Number.isFinite(n)) return indian(n, 0);
  if (unit === "%" && Number.isFinite(n)) return indian(n) + "%";
  if (unit === "x" && Number.isFinite(n)) return indian(n) + "x";
  if (unit === "INR/share" && Number.isFinite(n)) return "₹" + indian(n);
  return String(value);
}

export function periodLabel(p?: string | null): string {
  if (!p) return "";
  const m = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
  const stub = /^(\d+)M-(\d{4})-(\d{2})-\d{2}$/.exec(p);
  if (stub) return `${stub[1]}M to ${m[+stub[3] - 1]}-${stub[2]}`;
  const at = /^AT-(\d{4})-(\d{2})-\d{2}$/.exec(p);
  if (at) return `as at ${m[+at[2] - 1]}-${at[1]}`;
  return p;
}

export const STATUS_TONE: Record<string, string> = {
  PASS: "pass", FAIL: "fail", CONDITIONAL: "cond", MANUAL_REVIEW: "manual",
  verified: "pass", needs_review: "cond", conflict: "fail", not_found: "fail", rejected: "fail", corrected: "ai",
  critical: "fail", high: "fail", medium: "cond", low: "muted", open: "cond", resolved: "pass",
};
