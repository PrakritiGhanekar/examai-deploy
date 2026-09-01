import { cookies } from "next/headers";

const API_BASE_URL = process.env.API_BASE_URL || "http://localhost:8000";

// Call this from Server Components / route handlers only (uses next/headers).
export async function getServerUser() {
  const cookieStore = await cookies();
  const token = cookieStore.get("examai_token")?.value;
  if (!token) return null;

  const res = await fetch(`${API_BASE_URL}/auth/me`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });

  if (!res.ok) return null;
  return res.json();
}