import { proxyExam } from "../../../../../../../lib/examProxy";

/**
 * Upload a photo of a handwritten answer.
 *
 * The body is forwarded as raw bytes with the browser's own Content-Type
 * header, boundary and all. Parsing the multipart payload here and rebuilding
 * it would change the bytes the backend validates, and the backend is the one
 * that decides whether this is really an image.
 */
export async function POST(request, context) {
  const { examId, questionId } = await context.params;

  const contentType = request.headers.get("content-type");
  const body = await request.arrayBuffer();

  return proxyExam(examId, `/answers/${questionId}/image`, {
    method: "POST",
    headers: contentType ? { "Content-Type": contentType } : {},
    body: Buffer.from(body),
  });
}

export async function DELETE(request, context) {
  const { examId, questionId } = await context.params;
  return proxyExam(examId, `/answers/${questionId}/image`, { method: "DELETE" });
}
