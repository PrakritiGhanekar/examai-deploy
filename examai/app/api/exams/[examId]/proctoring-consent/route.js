import { proxyExam } from "../../../../../lib/examProxy";

/** Records agreement to webcam monitoring before the camera is opened. */
export async function POST(request, context) {
  const { examId } = await context.params;
  const body = await request.text();

  return proxyExam(examId, "/proctoring-consent", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body || JSON.stringify({ accepted: true }),
  });
}
