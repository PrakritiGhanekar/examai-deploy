"use client";

import { useRouter } from "next/navigation";

import StudentHome from "../../../components/student/StudentHome";
import { DEMO_STUDENT } from "../../../lib/mockData";

export default function StudentDemoPage() {
  const router = useRouter();
  return <StudentHome user={DEMO_STUDENT} onEnterExam={() => router.push("/demo/exam")} />;
}
