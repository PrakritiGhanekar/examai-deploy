import { NextResponse } from "next/server";

import { EXAM_ID_COOKIE, EXAM_TOKEN_COOKIE, callExam, examCookieOptions } from "./examSession";

/**
 * The boilerplate every exam route was repeating: call the backend with the
 * exam token, hand back the response, and write the cookie if callExam had to
 * rotate the token mid-sitting.
 *
 * Collected here because a route that forgets the cookie write silently costs
 * the candidate their session fifteen minutes later, when the token it should
 * have persisted expires and the next call issues a third one.
 */
export async function proxyExam(examId, path, init = {}) {
  let result;
  try {
    result = await callExam(examId, path, init);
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
