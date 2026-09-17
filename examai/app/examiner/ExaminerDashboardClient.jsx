"use client";

import { useRouter } from "next/navigation";

import ExaminerWorkspace from "../../components/examiner/ExaminerWorkspace";

/**
 * The live examiner portal. No `data` prop, so the workspace loads everything
 * from the API — the /demo route is the one that passes mock rows.
 *
 * Creating an exam is a tab inside the workspace, not a separate screen, so
 * there is nothing to swap in here.
 */
export default function ExaminerDashboardClient({ user }) {
  const router = useRouter();

  async function handleLogout() {
    await fetch("/api/auth/logout", { method: "POST" });
    router.push("/login");
  }

  return <ExaminerWorkspace user={user} onLogout={handleLogout} />;
}
