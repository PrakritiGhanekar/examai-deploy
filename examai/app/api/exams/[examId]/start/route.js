import { NextResponse } from "next/server";
import { EXAM_ID_COOKIE, EXAM_TOKEN_COOKIE, examCookieOptions, issueExamToken } from "../../../../../lib/examSession";

// Admit the student and stash the exam token in an httpOnly cookie for normal
// requests. A copy is returned only for the WebSocket's first auth frame,
// because the browser WebSocket API cannot attach that cookie as a custom
// Authorization header.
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
    // The browser WebSocket API cannot attach the httpOnly cookie or an
    // Authorization header. Return the exam-scoped, short-lived token to the
    // attempt page so it can authenticate the first socket frame.
    socket_token: issued.data.access_token,
  });
  response.cookies.set(EXAM_TOKEN_COOKIE, issued.data.access_token, examCookieOptions);
  response.cookies.set(EXAM_ID_COOKIE, String(examId), examCookieOptions);
  return response;
}
