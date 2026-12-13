// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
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

const KEEP = new Set(["SME", "IPO", "RHP", "NSE", "BSE", "SEBI", "OFS", "LLP", "AU", "ICICI", "HDFC", "IIFL", "JM", "CME"]);
/** Issuer names arrive as printed on the cover (often in capitals): shown in title case, acronyms kept. */
export function issuerName(s?: string | null): string {
  if (!s) return "";
  if (/[a-z]/.test(s)) return s;
  return s.split(/(\s+)/).map((w) => {
    const bare = w.replace(/[^A-Z]/g, "");
    if (KEEP.has(bare) || w.length <= 1) return w;
    return w.charAt(0) + w.slice(1).toLowerCase();
  }).join("");
}

/** 2026-10-14 → 14 Oct 2026 (display only). */
export function day(iso?: string | null): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
  if (!m) return iso || "";
  return `${+m[3]} ${"Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[+m[2] - 1]} ${m[1]}`;
}

/** A date printed in words ("Thursday, October 15, 2026") or ISO, shown as 15 Oct 2026; anything else unchanged. */
export function shortDate(v?: string | null): string {
  if (!v) return "";
  if (/^\d{4}-\d{2}-\d{2}/.test(v)) return day(v);
  const m = /([A-Z][a-z]+)\s+(\d{1,2}),?\s+(\d{4})/.exec(v);
  if (!m) return v;
  const i = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ").indexOf(m[1].slice(0, 3));
  return i < 0 ? v : `${+m[2]} ${m[1].slice(0, 3)} ${m[3]}`;
}
