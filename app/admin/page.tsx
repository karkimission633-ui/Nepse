import { createClient } from "@/lib/supabase/server";
import { redirect } from "next/navigation";
import AdminUsersClient from "./admin-users-client";

export const dynamic = "force-dynamic";

export default async function AdminPage() {
  const supabase = await createClient();

  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect("/login");
  }

  // Fetch all profiles (admin RLS allows this)
  const { data: users, error } = await supabase
    .from("profiles")
    .select("id, username, display_name, role, is_active, created_at")
    .order("created_at", { ascending: false });

  if (error) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700">
        Error loading users: {error.message}
      </div>
    );
  }

  return <AdminUsersClient users={users ?? []} />;
}
