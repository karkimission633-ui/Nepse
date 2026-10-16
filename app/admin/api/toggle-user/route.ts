import { createClient } from "@/lib/supabase/server";
import { createAdminClient } from "@/lib/supabase/admin";
import { NextRequest, NextResponse } from "next/server";

/**
 * POST /admin/api/toggle-user
 * Admin-only: enables or disables a user account.
 */
export async function POST(request: NextRequest) {
  try {
    // 1. Verify the caller is an active admin
    const supabase = await createClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();

    if (!user) {
      return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
    }

    const { data: adminProfile } = await supabase
      .from("profiles")
      .select("role, is_active")
      .eq("id", user.id)
      .single();

    if (!adminProfile || adminProfile.role !== "admin" || !adminProfile.is_active) {
      return NextResponse.json({ error: "Forbidden" }, { status: 403 });
    }

    // 2. Parse input
    const body = await request.json();
    const { user_id, is_active } = body;

    if (!user_id || typeof is_active !== "boolean") {
      return NextResponse.json(
        { error: "user_id and is_active (boolean) are required" },
        { status: 400 }
      );
    }

    // Prevent admin from disabling themselves
    if (user_id === user.id) {
      return NextResponse.json(
        { error: "Cannot disable your own account" },
        { status: 400 }
      );
    }

    const adminClient = createAdminClient();

    // 3. Update profile
    const { error: profileError } = await adminClient
      .from("profiles")
      .update({ is_active })
      .eq("id", user_id);

    if (profileError) {
      return NextResponse.json(
        { error: profileError.message },
        { status: 500 }
      );
    }

    // 4. Ban/unban in Supabase Auth
    if (!is_active) {
      // Ban the user (effectively disabling their auth)
      await adminClient.auth.admin.updateUserById(user_id, {
        ban_duration: "876600h", // ~100 years
      });
    } else {
      // Unban the user
      await adminClient.auth.admin.updateUserById(user_id, {
        ban_duration: "none",
      });
    }

    // 5. Audit log
    await adminClient.from("audit_log").insert({
      admin_id: user.id,
      action: is_active ? "enable_user" : "disable_user",
      target_user_id: user_id,
      details: { is_active },
    });

    return NextResponse.json({ success: true });
  } catch {
    return NextResponse.json(
      { error: "Internal server error" },
      { status: 500 }
    );
  }
}
