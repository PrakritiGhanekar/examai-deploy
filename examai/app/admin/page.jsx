import { redirect } from "next/navigation";
import { getServerUser } from "../../lib/auth";
import AdminDashboardClient from "./AdminDashboardClient";

export default async function AdminPage() {
  const user = await getServerUser();

  if (!user) {
    redirect("/login");
  }
  if (user.role !== "Admin") {
    redirect("/login"); 
  }

  return <AdminDashboardClient user={user} />;
}