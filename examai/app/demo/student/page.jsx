"use client";

import { useRouter } from "next/navigation";

import StudentHome from "../../../components/student/StudentHome";
import { DEMO_STUDENT, STUDENT_CARDS } from "../../../lib/mockData";

export default function StudentDemoPage() {
  const router = useRouter();
  // Passing `cards` is what stops StudentHome fetching, so this renders with
  // no backend running.
  return (
    <StudentHome
      user={DEMO_STUDENT}
      cards={STUDENT_CARDS}
      onEnterExam={() => router.push("/demo/exam")}
    />
  );
}
