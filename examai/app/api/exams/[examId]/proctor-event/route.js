import { proxyExam } from "../../../../../lib/examProxy";

/** Record a browser-side exam restriction event using the bound exam token. */
export async function POST(request, context) {
  const { examId } = await context.params;
  const body = await request.text();

  return proxyExam(examId, "/proctor/events", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body,
  });
}
