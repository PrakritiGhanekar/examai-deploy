import { redirect } from "next/navigation";
import { getServerUser } from "../../../../lib/auth";
import ExamAttempt from "../../../../components/ExamAttempt";

export default async function StudentExamPage({ params }) {
  const user = await getServerUser();

  if (!user) redirect("/login");
  if (user.role !== "Student") redirect("/login");

  const { examId } = await params;
  return <ExamAttempt examId={examId} />;
}
