"use client";
import { useEffect, useState } from "react";

const PUBLIC_PAGES = ["/login", "/accept-invite"];

/** Not logged in (or session expired) -> go to the login page and come back afterwards. */
export function toLogin() {
  if (typeof window === "undefined" || PUBLIC_PAGES.some((p) => window.location.pathname.startsWith(p))) return;
  const next = encodeURIComponent(window.location.pathname + window.location.search);
  window.location.href = `/login?next=${next}`;
}

async function parse(r: Response) {
  if (r.status === 401) toLogin();
  const body = await r.json().catch(() => null);
  if (!r.ok) throw new Error(body?.detail ? (typeof body.detail === "string" ? body.detail : "Invalid input") : `HTTP ${r.status}`);
  return body;
}

/** POST / PATCH / DELETE with the CSRF header the API requires. */
export async function apiSend<T = unknown>(method: "POST" | "PATCH" | "DELETE", path: string, body?: unknown): Promise<T> {
  const r = await fetch(`/api${path}`, {
    method,
    headers: { "Content-Type": "application/json", "X-Requested-With": "cbi" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return parse(r);
}

/** Fetch JSON from the FastAPI backend (proxied at /api by next.config.mjs). `reload` re-fetches when it changes. */
export function useApi<T>(path: string | null, reload: number = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(!!path);

  useEffect(() => {
    if (!path) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetch(`/api${path}`)
      .then(parse)
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(String(e.message ?? e)))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [path, reload]);

  return { data, error, loading };
}
