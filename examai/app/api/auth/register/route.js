import { NextResponse } from "next/server";
import { useSecureCookies } from "@/lib/cookieSecurity";

const API_BASE_URL = process.env.API_BASE_URL || "http://localhost:8000";

export async function POST(request) {
  const { name, email, password, code } = await request.json();

  let backendRes;
  try {
    backendRes = await fetch(`${API_BASE_URL}/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, email, password, code }),
    });
  } catch {
    return NextResponse.json(
      { error: "Could not reach the server. Is the backend running?" },
      { status: 502 }
    );
  }

  const data = await backendRes.json().catch(() => ({}));

  if (!backendRes.ok) {
    // FastAPI validation errors arrive as a list of objects; flatten to a line.
    const detail = Array.isArray(data.detail)
      ? data.detail.map((d) => d.msg).join(" ")
      : data.detail;
    return NextResponse.json(
      { error: detail || "Registration failed." },
      { status: backendRes.status }
    );
  }

  // Registration signs the new account straight in, so the cookie is set here
  // exactly as /api/auth/login sets it.
  const response = NextResponse.json({ user: data.user });
  response.cookies.set("examai_token", data.access_token, {
    httpOnly: true,
    secure: useSecureCookies,
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60,
  });
  return response;
}
