const API_BASE_URL = (process.env.API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

/**
 * Stream backend uploads through the same origin as the Next app.
 *
 * FastAPI stores /uploads/... paths, which work locally because both services
 * share a host. In production the UI is on Vercel and the files are on Render;
 * this bridge keeps stored database URLs portable between both environments.
 */
export async function GET(request, context) {
  const { path } = await context.params;
  if (!Array.isArray(path) || path.length === 0 || path.some((part) => part === "." || part === "..")) {
    return new Response("Invalid image path.", { status: 400 });
  }
  const safePath = (path || []).map(encodeURIComponent).join("/");
  const upstream = await fetch(`${API_BASE_URL}/uploads/${safePath}`, { cache: "no-store" });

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
