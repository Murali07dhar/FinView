import { useCallback, useEffect, useState } from "react";
import type { Issue } from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string, public errors: Issue[] = [], public warnings: Issue[] = []) {
    super(message);
  }
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const isForm = body instanceof FormData;
  const headers: Record<string, string> = { "X-FinLens-Request": "1" };
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method, headers, credentials: "same-origin",
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Cannot reach the server");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && path !== "/auth/login" && path !== "/auth/me") window.dispatchEvent(new Event("signed-out"));
    const d = data?.detail;
    if (typeof d === "string") throw new ApiError(res.status, d);
    const errors: Issue[] = d?.errors ?? [];
    const summary = errors.slice(0, 4).map((e) => `${e.field}: ${e.message}`).join("; ");
    throw new ApiError(res.status, d?.message ? `${d.message}${summary ? ` — ${summary}` : ""}` : `Request failed (${res.status})`,
      errors, d?.warnings ?? []);
  }
  return data as T;
}

/** Load a GET endpoint; ignores stale responses. */
export function useApi<T>(path: string | null) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string }>({ path: null });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    api<T>(path).then(
      (data) => live && setState({ path, data }),
      (e: Error) => live && setState({ path, error: e.message }),
    );
    return () => { live = false; };
  }, [path, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  const current = state.path === path;
  return { data: current ? state.data : undefined, error: current ? state.error : undefined,
    loading: !!path && !current, reload };
}

export const query = (params: Record<string, string | number | null | undefined>) => {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => { if (v !== null && v !== undefined && v !== "") q.set(k, String(v)); });
  const s = q.toString();
  return s ? `?${s}` : "";
};
