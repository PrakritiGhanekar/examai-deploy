"use client";

import { useRouter } from "next/navigation";
import ExaminerDashboard from "../../components/ExaminerDashboard";

export default function ExaminerDashboardClient({ user }) {
  const router = useRouter();

  async function handleLogout() {
    await fetch("/api/auth/logout", { method: "POST" });
    router.push("/login");
  }

  return <ExaminerDashboard user={user} onLogout={handleLogout} />;
}