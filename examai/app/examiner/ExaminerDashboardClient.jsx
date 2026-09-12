"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

import ExaminerWorkspace from "../../components/examiner/ExaminerWorkspace";
import ExamCreationWorkspace from "../../components/builder/ExamCreationWorkspace";

/**
 * The live examiner portal. No `data` prop, so the workspace loads everything
 * from the API — the /demo route is the one that passes mock rows.
 */
export default function ExaminerDashboardClient({ user }) {
  const router = useRouter();
  const [creating, setCreating] = useState(false);

  async function handleLogout() {
    await fetch("/api/auth/logout", { method: "POST" });
    router.push("/login");
  }

  if (creating) {
    return (
      <ExamCreationWorkspace
        onCancel={() => setCreating(false)}
        onCreated={() => setCreating(false)}
      />
    );
  }

  return (
    <ExaminerWorkspace
      user={user}
      onLogout={handleLogout}
      onCreateExam={() => setCreating(true)}
    />
  );
}
