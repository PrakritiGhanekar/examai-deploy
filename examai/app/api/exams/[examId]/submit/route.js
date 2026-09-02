import { NextResponse } from "next/server";
import { EXAM_ID_COOKIE, EXAM_TOKEN_COOKIE, callExam } from "../../../../../lib/examSession";

export async function POST(request, context) {
  const { examId } = await context.params;

  let result;
  try {
    result = await callExam(examId, "/submit", { method: "POST" });
  } catch {
    return NextResponse.json(
      { detail: "Could not reach the API. Is the backend running?" },
      { status: 502 }
    );
  }

  const response = NextResponse.json(result.data, { status: result.status });

  // The sitting is over either way — a successful submit, or a session the
  // backend already considers finished. Drop the token so a stale cookie
  // cannot be replayed against the next exam.
  if (result.status < 400 || result.status === 409) {
    response.cookies.set(EXAM_TOKEN_COOKIE, "", { path: "/", maxAge: 0 });
    response.cookies.set(EXAM_ID_COOKIE, "", { path: "/", maxAge: 0 });
  }
  return response;
}
