import { proxyExam } from "../../../../../../lib/examProxy";

/**
 * One question's answer. PUT upserts, DELETE clears it back to unattempted —
 * which on a negatively-marked paper is the difference between scoring zero
 * and taking the penalty, so it is a real operation rather than a convenience.
 */
export async function PUT(request, context) {
  const { examId, questionId } = await context.params;
  const body = await request.text();

  return proxyExam(examId, `/answers/${questionId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body,
  });
}

export async function DELETE(request, context) {
  const { examId, questionId } = await context.params;
  return proxyExam(examId, `/answers/${questionId}`, { method: "DELETE" });
}
