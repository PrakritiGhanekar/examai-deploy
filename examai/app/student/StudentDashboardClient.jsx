"use client";

import { useRouter } from "next/navigation";
import StudentDashboard from "../../components/StudentDashboard";

export default function StudentDashboardClient({ user }) {
  const router = useRouter();

  async function handleLogout() {
    await fetch("/api/auth/logout", { method: "POST" });
    router.push("/login");
  }

  return <StudentDashboard user={user} onLogout={handleLogout} />;
}