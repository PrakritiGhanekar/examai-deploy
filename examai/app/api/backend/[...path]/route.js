import { NextResponse } from "next/server";
import { cookies } from "next/headers";

const API_BASE_URL = process.env.API_BASE_URL || "http://localhost:8000";

// A pass-through to FastAPI carrying the signed-in user's login token.
//
// The token lives in an httpOnly cookie so page scripts can never read it, and
// this route is what lets a client component still call the API: the browser
// sends the cookie to our own origin, and only the server attaches the bearer
// header. That is strictly better than handing the token to JavaScript, which
// is the usual alternative. It grants nothing extra — every path it forwards
// to is role-checked by FastAPI exactly as if it had been called directly.
async function forward(request, context) {
  const { path } = await context.params;

  const cookieStore = await cookies();
  const token = cookieStore.get("examai_token")?.value;
  if (!token) {
    return NextResponse.json({ detail: "Not signed in." }, { status: 401 });
  }

  const { search } = new URL(request.url);
  const init = {
    method: request.method,
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  };

  if (!["GET", "HEAD"].includes(request.method)) {
    if (request.headers.get("content-type")?.includes("multipart/form-data")) {
      init.body = await request.formData();
    } else {
      const body = await request.text();
      if (body) {
        init.headers["Content-Type"] = "application/json";
        init.body = body;
      }
    }
  }

  let backendRes;
  try {
    backendRes = await fetch(`${API_BASE_URL}/${path.join("/")}${search}`, init);
  } catch {
    return NextResponse.json(
      { detail: "Could not reach the API. Is the backend running?" },
      { status: 502 }
    );
  }

  if (backendRes.status === 204) {
    return new NextResponse(null, { status: 204 });
  }

  const text = await backendRes.text();
  try {
    return NextResponse.json(JSON.parse(text), { status: backendRes.status });
  } catch {
    return NextResponse.json({ detail: text }, { status: backendRes.status });
  }
}

export const GET = forward;
export const POST = forward;
export const PUT = forward;
export const PATCH = forward;
export const DELETE = forward;
