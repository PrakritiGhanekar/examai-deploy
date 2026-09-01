import { redirect } from "next/navigation";
import { getServerUser } from "../../lib/auth";
import StudentDashboardClient from "./StudentDashboardClient";
 
export default async function StudentPage() {
  const user = await getServerUser();
 
  if (!user) redirect("/login");
  if (user.role !== "Student") redirect("/login");
 
  return <StudentDashboardClient user={user} />;
}
 