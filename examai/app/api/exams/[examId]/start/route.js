import { NextResponse } from "next/server";
import { EXAM_ID_COOKIE, EXAM_TOKEN_COOKIE, examCookieOptions, issueExamToken } from "../../../../../lib/examSession";

// Admit the student and stash the exam token server-side. The token itself is
// never returned to the browser — the attempt page works entirely through the
// paper / answers / submit routes, which read it back out of the cookie.
export async function POST(request, context) {
  const { examId } = await context.params;

  let issued;
  try {
    issued = await issueExamToken(examId);
  } catch {
    return NextResponse.json(
      { detail: "Could not reach the API. Is the backend running?" },
      { status: 502 }
    );
  }

  if (issued.status >= 400) {
    return NextResponse.json(issued.data, { status: issued.status });
  }

  const response = NextResponse.json({
    exam_id: issued.data.exam_id,
    session_id: issued.data.session_id,
  });
  response.cookies.set(EXAM_TOKEN_COOKIE, issued.data.access_token, examCookieOptions);
  response.cookies.set(EXAM_ID_COOKIE, String(examId), examCookieOptions);
  return response;
}
