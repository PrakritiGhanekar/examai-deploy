import { redirect } from "next/navigation";
import { getServerUser } from "../../lib/auth";
import ExaminerDashboardClient from "./ExaminerDashboardClient";

export default async function ExaminerPage() {
  const user = await getServerUser();

  if (!user) redirect("/login");
  if (user.role !== "Examiner") redirect("/login");

  return <ExaminerDashboardClient user={user} />;
}