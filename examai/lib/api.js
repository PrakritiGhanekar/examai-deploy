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
  const isFormData = typeof FormData !== "undefined" && body instanceof FormData;
  let res;
  try {
    res = await fetch(`/api/backend${path}`, {
      method,
      headers: body && !isFormData ? { "Content-Type": "application/json" } : undefined,
      body: body ? (isFormData ? body : JSON.stringify(body)) : undefined,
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

  if (!res.ok) throw new ApiError(errorDetail(payload, `Request failed (${res.status}).`), res.status);

  return payload;
}

/**
 * Turn a FastAPI error body into something a person can read.
 *
 * `detail` is a plain string for the errors this app raises deliberately, and
 * those are written to be shown as-is — "1 answer(s) still awaiting examiner
 * review" is more use than "Conflict". But a validation failure returns
 * `detail` as an ARRAY of objects, and handing that to React as a child
 * either renders blank or throws. Mid-exam that would take the whole attempt
 * screen down over a malformed request, so every error path flattens through
 * here rather than trusting the shape.
 */
export function errorDetail(payload, fallback = "That request was rejected.") {
  const detail = payload?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((d) => (typeof d === "string" ? d : d?.msg))
      .filter(Boolean);
    if (messages.length) return messages.join(" ");
  }
  if (detail && typeof detail === "object" && typeof detail.msg === "string") return detail.msg;
  return fallback;
}

export function uploadAssetUrl(url) {
  if (!url) return null;
  return url.startsWith("/uploads/") ? `/api/media/${url.slice("/uploads/".length)}` : url;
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
export function useApiData(path, { fallback = null, enabled = true, pollMs = 0 } = {}) {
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

  /**
   * Background polling, off unless a caller asks for it.
   *
   * Two things it deliberately does NOT do. It never sets loading, so a
   * refresh cannot flash a spinner over a page someone is reading. And it
   * keeps the last good data when a poll fails, because a momentary network
   * blip should not blank a dashboard that was fine a second ago — the next
   * poll will either recover or the user will act on stale data that is only
   * seconds old.
   *
   * It also pauses while the tab is hidden and refetches on the way back, so
   * a laptop left open overnight is not making a request a minute all night,
   * and someone returning to the tab sees current data rather than yesterday's.
   */
  useEffect(() => {
    if (isDemo || !enabled || !pollMs) return undefined;
    let cancelled = false;

    const refresh = () => {
      if (cancelled || document.hidden) return;
      api
        .get(path)
        .then((data) => {
          if (!cancelled) setState({ data, loading: false, error: null });
        })
        .catch(() => {
          // Keep what is on screen; the next poll decides.
        });
    };

    const onVisible = () => {
      if (!document.hidden) refresh();
    };

    const timer = setInterval(refresh, pollMs);
    document.addEventListener("visibilitychange", onVisible);

    return () => {
      cancelled = true;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [path, isDemo, enabled, pollMs]);

  return { ...state, reload: load };
}
