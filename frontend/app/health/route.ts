// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
// Liveness of the whole demo for uptime checks and the status page: this web app, plus the API's own /health.
// Public, and it returns no document, user or run data.
export const dynamic = "force-dynamic";

const INTERNAL_API = process.env.TATHYA_API_INTERNAL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export async function GET() {
  const t0 = Date.now();
  let api: Record<string, unknown> = { ok: false };
  try {
    const r = await fetch(`${INTERNAL_API}/health`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
    api = { ...(await r.json()), http: r.status };
  } catch {
    api = { ok: false, error: "API unreachable" };
  }
  const body = { ok: api.ok === true, web: { ok: true }, api: { ...api, latency_ms: Date.now() - t0 }, checked_at: new Date().toISOString() };
  return Response.json(body, { status: body.ok ? 200 : 503, headers: { "Cache-Control": "no-store" } });
}
