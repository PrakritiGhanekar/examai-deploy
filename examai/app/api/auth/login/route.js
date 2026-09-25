import { NextResponse } from "next/server";
import { useSecureCookies } from "@/lib/cookieSecurity";

const API_BASE_URL = process.env.API_BASE_URL || "http://localhost:8000";

export async function POST(request) {
  const { email, password } = await request.json();

  const backendRes = await fetch(`${API_BASE_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });

  if (!backendRes.ok) {
    const err = await backendRes.json().catch(() => ({}));
    return NextResponse.json(
      { error: err.detail || "Invalid email or password." },
      { status: backendRes.status }
    );
  }

  const data = await backendRes.json(); // { access_token, token_type, user }

  const response = NextResponse.json({ user: data.user });

  // httpOnly means client-side JS can never read this token (mitigates XSS
  // token theft). The browser still sends it automatically on every request
  // to this same origin, which is all we need since our API routes proxy
  // to the FastAPI backend.
  response.cookies.set("examai_token", data.access_token, {
    httpOnly: true,
    secure: useSecureCookies,
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60, // 1 hour, matches backend ACCESS_TOKEN_EXPIRE_MINUTES
  });

  return response;
}
