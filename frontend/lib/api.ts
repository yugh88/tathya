// Thin API client. Token lives in sessionStorage (cleared when the tab closes).
export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type User = { user: string; role: "analyst" | "reviewer" | "approver" | "auditor"; name: string };

export function session(): (User & { token: string }) | null {
  if (typeof window === "undefined") return null;
  const raw = sessionStorage.getItem("tathya.session");
  return raw ? JSON.parse(raw) : null;
}

export function logout() {
  sessionStorage.removeItem("tathya.session");
  window.location.href = "/login";
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export async function api<T = any>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const s = session();
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) };
  if (s) headers.Authorization = `Bearer ${s.token}`;
  let body = init.body;
  if (init.json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(init.json); }
  const r = await fetch(API + path, { ...init, headers, body });
  if (r.status === 401 && typeof window !== "undefined" && !path.includes("/auth/")) { logout(); throw new ApiError(401, "session expired"); }
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch { /* keep status text */ }
    throw new ApiError(r.status, typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  const ct = r.headers.get("content-type") || "";
  return (ct.includes("json") ? r.json() : (r.blob() as any)) as Promise<T>;
}

// Authenticated image/file fetch → object URL (keeps the bearer token out of URLs)
export async function blobUrl(path: string): Promise<string> {
  const b = await api<Blob>(path);
  return URL.createObjectURL(b);
}
