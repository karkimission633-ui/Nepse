import { createClient } from "@/lib/supabase/server";
import { redirect } from "next/navigation";
import { connection } from "next/server";
import DashboardClient from "./dashboard-client";

export const instant = false;

export default async function DashboardPage() {
  await connection();
  const supabase = await createClient();

  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect("/login");
  }

  const { data: profile } = await supabase
    .from("profiles")
    .select("username, display_name, role")
    .eq("id", user.id)
    .single();

  const { data: account } = await supabase
    .from("accounts")
    .select("cash, starting_cash")
    .eq("user_id", user.id)
    .single();

  return (
    <DashboardClient
      username={profile?.username ?? "unknown"}
      displayName={profile?.display_name ?? profile?.username ?? "User"}
      role={profile?.role ?? "user"}
      cash={account?.cash ?? 0}
      startingCash={account?.starting_cash ?? 0}
    />
  );
}
