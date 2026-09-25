import { cookies } from "next/headers";
import { useSecureCookies } from "@/lib/cookieSecurity";

const API_BASE_URL = process.env.API_BASE_URL || "http://localhost:8000";

// The exam access token is kept in its own httpOnly cookie, separate from the
// login token. Two different things are being carried: the login token says
// who you are, the exam token says you are admitted to one specific sitting.
// Neither is ever handed to page scripts.
export const EXAM_TOKEN_COOKIE = "examai_exam_token";
export const EXAM_ID_COOKIE = "examai_exam_id";

export const examCookieOptions = {
  httpOnly: true,
  secure: useSecureCookies,
  sameSite: "lax",
  path: "/",
  maxAge: 60 * 60 * 4,
};

async function readJson(res) {
  const text = await res.text();
  try {
    return JSON.parse(text);
  } catch {
    return { detail: text };
  }
}

/**
 * Admit the signed-in student to an exam, using their login token. Returns the
 * fresh exam token; issuing again rotates it, which is what invalidates a copy
 * someone else was handed.
 */
export async function issueExamToken(examId) {
  const cookieStore = await cookies();
  const login = cookieStore.get("examai_token")?.value;
  if (!login) {
    return { status: 401, data: { detail: "Not signed in." } };
  }

  const res = await fetch(`${API_BASE_URL}/exams/${examId}/access-token`, {
    method: "POST",
    headers: { Authorization: `Bearer ${login}`, "Content-Type": "application/json" },
    body: "{}",
    cache: "no-store",
  });
  return { status: res.status, data: await readJson(res) };
}

/**
 * Call an exam endpoint with the stored exam token.
 *
 * Exam tokens are deliberately short-lived — fifteen minutes by default — and
 * an exam runs far longer than that, so one will expire mid-sitting. Rather
 * than run a client heartbeat, a 401 is treated as "the token aged out" and a
 * new one is issued from the login cookie, once, before retrying. The backend
 * refuses re-issue for a submitted session or a closed window, so this cannot
 * resurrect a sitting that is genuinely over.
 *
 * Returns { status, data, token } where token is set only if it changed and
 * the caller therefore needs to write the cookie back.
 */
export async function callExam(examId, path, init = {}) {
  const cookieStore = await cookies();
  const storedExamId = cookieStore.get(EXAM_ID_COOKIE)?.value;
  let token = cookieStore.get(EXAM_TOKEN_COOKIE)?.value;
  let rotated = null;

  // A token held for a different exam is no use here; go straight to issuing.
  if (!token || storedExamId !== String(examId)) {
    const issued = await issueExamToken(examId);
    if (issued.status >= 400) return { ...issued, token: null };
    token = issued.data.access_token;
    rotated = token;
  }

  const send = (bearer) =>
    fetch(`${API_BASE_URL}/exams/${examId}${path}`, {
      ...init,
      headers: {
        ...(init.headers || {}),
        Authorization: `Bearer ${bearer}`,
      },
      cache: "no-store",
    });

  let res = await send(token);

  if (res.status === 401) {
    const issued = await issueExamToken(examId);
    if (issued.status >= 400) return { ...issued, token: null };
    token = issued.data.access_token;
    rotated = token;
    res = await send(token);
  }

  return { status: res.status, data: await readJson(res), token: rotated };
}
