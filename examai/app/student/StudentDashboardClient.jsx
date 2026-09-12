"use client";

import { useRouter } from "next/navigation";

import StudentHome from "../../components/student/StudentHome";

/**
 * The live student portal. No `cards` prop, so StudentHome loads
 * /dashboard/student itself.
 */
export default function StudentDashboardClient({ user }) {
  const router = useRouter();

  async function handleLogout() {
    await fetch("/api/auth/logout", { method: "POST" });
    router.push("/login");
  }

  return (
    <StudentHome
      user={user}
      onLogout={handleLogout}
      onEnterExam={(examId) => router.push(`/student/exam/${examId}`)}
    />
  );
}
