import { NextResponse } from "next/server";
import { EXAM_ID_COOKIE, EXAM_TOKEN_COOKIE, callExam, examCookieOptions } from "../../../../../lib/examSession";

export async function GET(request, context) {
  const { examId } = await context.params;

  let result;
  try {
    result = await callExam(examId, "/paper", { method: "GET" });
  } catch {
    return NextResponse.json(
      { detail: "Could not reach the API. Is the backend running?" },
      { status: 502 }
    );
  }

  const response = NextResponse.json(result.data, { status: result.status });
  if (result.token) {
    response.cookies.set(EXAM_TOKEN_COOKIE, result.token, examCookieOptions);
    response.cookies.set(EXAM_ID_COOKIE, String(examId), examCookieOptions);
  }
  return response;
}
