"use client";

import { useRouter } from "next/navigation";
import AdminDashboard from "../../components/AdminDashboard";

export default function AdminDashboardClient({ user }) {
  const router = useRouter();

  async function handleLogout() {
    await fetch("/api/auth/logout", { method: "POST" });
    router.push("/login");
  }

  return <AdminDashboard user={user} onLogout={handleLogout} />;
}