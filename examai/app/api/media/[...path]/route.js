import { cookies } from "next/headers";

const API_BASE_URL = (process.env.API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

/**
 * Stream backend uploads through the same origin as the Next app.
 *
 * FastAPI stores /uploads/... paths, which work locally because both services
 * share a host. When the UI and API use different hosts, this bridge keeps
 * stored database URLs portable without exposing the backend hostname.
 */
export async function GET(request, context) {
  const { path } = await context.params;
  if (!Array.isArray(path) || path.length === 0 || path.some((part) => part === "." || part === "..")) {
    return new Response("Invalid image path.", { status: 400 });
  }
  const cookieStore = await cookies();
  const token = cookieStore.get("examai_token")?.value;
  if (!token) {
    return new Response("Not signed in.", { status: 401 });
  }
  const safePath = (path || []).map(encodeURIComponent).join("/");
  const upstream = await fetch(`${API_BASE_URL}/media/${safePath}`, {
    cache: "no-store",
    headers: { Authorization: `Bearer ${token}` },
  });

  if (!upstream.ok || !upstream.body) {
    return new Response("Image not found.", { status: upstream.status || 404 });
  }

  const headers = new Headers();
  const contentType = upstream.headers.get("content-type");
  const contentLength = upstream.headers.get("content-length");
  if (contentType) headers.set("Content-Type", contentType);
  if (contentLength) headers.set("Content-Length", contentLength);
  headers.set("Cache-Control", "private, max-age=300");
  headers.set("X-Content-Type-Options", "nosniff");

  return new Response(upstream.body, { status: 200, headers });
}
