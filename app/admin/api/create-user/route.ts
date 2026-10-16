import { createClient } from "@/lib/supabase/server";
import { createAdminClient } from "@/lib/supabase/admin";
import { NextRequest, NextResponse } from "next/server";

const USERNAME_RE = /^[a-z0-9_.-]{3,24}$/;

/**
 * POST /admin/api/create-user
 * Admin-only: creates a new user account.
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

    // 2. Parse and validate input
    const body = await request.json();
    const { username, display_name, password, starting_cash } = body;

    if (!username || !USERNAME_RE.test(username)) {
      return NextResponse.json(
        {
          error:
            "Username must be 3-24 characters: lowercase letters, numbers, dots, hyphens, underscores",
        },
        { status: 400 }
      );
    }

    if (!password || password.length < 8) {
      return NextResponse.json(
        { error: "Password must be at least 8 characters" },
        { status: 400 }
      );
    }

    const cash = typeof starting_cash === "number" && starting_cash >= 0
      ? starting_cash
      : 50000;

    // 3. Use service-role client to create the auth user
    const adminClient = createAdminClient();

    const email = `${username}@nepsesim.local`;

    // Check if username already exists
    const { data: existing } = await adminClient
      .from("profiles")
      .select("id")
      .eq("username", username)
      .single();

    if (existing) {
      return NextResponse.json(
        { error: "Username already taken" },
        { status: 400 }
      );
    }

    // Create auth user
    const { data: authData, error: authError } =
      await adminClient.auth.admin.createUser({
        email,
        password,
        email_confirm: true,
      });

    if (authError || !authData.user) {
      return NextResponse.json(
        { error: authError?.message || "Failed to create auth user" },
        { status: 500 }
      );
    }

    const newUserId = authData.user.id;

    // Insert profile
    const { error: profileError } = await adminClient
      .from("profiles")
      .insert({
        id: newUserId,
        username,
        display_name: display_name || username,
        role: "user",
        is_active: true,
        must_change_password: true,
      });

    if (profileError) {
      // Rollback: delete the auth user
      await adminClient.auth.admin.deleteUser(newUserId);
      return NextResponse.json(
        { error: `Profile creation failed: ${profileError.message}` },
        { status: 500 }
      );
    }

    // Insert account
    const { error: accountError } = await adminClient
      .from("accounts")
      .insert({
        user_id: newUserId,
        cash,
        starting_cash: cash,
      });

    if (accountError) {
      // Rollback
      await adminClient.auth.admin.deleteUser(newUserId);
      return NextResponse.json(
        { error: `Account creation failed: ${accountError.message}` },
        { status: 500 }
      );
    }

    // Audit log
    await adminClient.from("audit_log").insert({
      admin_id: user.id,
      action: "create_user",
      target_user_id: newUserId,
      details: { username, starting_cash: cash },
    });

    return NextResponse.json({ username, id: newUserId }, { status: 201 });
  } catch {
    return NextResponse.json(
      { error: "Internal server error" },
      { status: 500 }
    );
  }
}
