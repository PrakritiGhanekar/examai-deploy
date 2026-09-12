"use client";

/**
 * Client-side access to the API.
 *
 * Everything goes through /api/backend/..., the Next route that attaches the
 * login token server-side. The token lives in an httpOnly cookie, so page
 * scripts cannot read it and cannot send it themselves — which is the point.
 * Nothing here ever sees a bearer token.
 *
 * The hook below takes a `fallback`. When one is supplied it is returned
 * immediately and no request is made: that is how the /demo routes render
 * from lib/mockData with no backend running, using the same components the
 * real routes use. One component, two data sources, no `demo` branches
 * scattered through the markup.
 */

import { useCallback, useEffect, useState } from "react";

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request(path, { method = "GET", body } = {}) {
  let res;
  try {
    res = await fetch(`/api/backend${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      cache: "no-store",
    });
  } catch {
    throw new ApiError("Could not reach the server. Check your connection.", 0);
  }

  if (res.status === 204) return null;

  const text = await res.text();
  let payload;
  try {
    payload = text ? JSON.parse(text) : null;
  } catch {
    payload = { detail: text };
  }

  if (!res.ok) {
    // FastAPI puts the human-readable reason in `detail`, and those messages
    // are written to be shown as-is — "1 answer(s) still awaiting examiner
    // review" is more use to an examiner than "Conflict".
    const detail =
      typeof payload?.detail === "string"
        ? payload.detail
        : Array.isArray(payload?.detail)
          ? payload.detail[0]?.msg || "That request was rejected."
          : `Request failed (${res.status}).`;
    throw new ApiError(detail, res.status);
  }

  return payload;
}

export const api = {
  get: (path) => request(path),
  post: (path, body) => request(path, { method: "POST", body }),
  put: (path, body) => request(path, { method: "PUT", body }),
  del: (path) => request(path, { method: "DELETE" }),
};

/**
 * Load one endpoint.
 *
 * `fallback` short-circuits the fetch entirely, which is what makes the demo
 * routes work offline. `reload` re-runs it, for after a mutation.
 */
export function useApiData(path, { fallback = null, enabled = true } = {}) {
  const isDemo = fallback !== null;
  const [state, setState] = useState(() =>
    isDemo
      ? { data: fallback, loading: false, error: null }
      : { data: null, loading: enabled, error: null }
  );

  const load = useCallback(async () => {
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const data = await api.get(path);
      setState({ data, loading: false, error: null });
    } catch (error) {
      setState({ data: null, loading: false, error: error.message });
    }
  }, [path]);

  useEffect(() => {
    if (isDemo || !enabled) return undefined;
    let cancelled = false;

    // setState happens in the async callback, never synchronously in the
    // effect body, so this does not cascade an extra render on mount.
    api
      .get(path)
      .then((data) => {
        if (!cancelled) setState({ data, loading: false, error: null });
      })
      .catch((error) => {
        if (!cancelled) setState({ data: null, loading: false, error: error.message });
      });

    return () => {
      cancelled = true;
    };
  }, [path, isDemo, enabled]);

  return { ...state, reload: load };
}
