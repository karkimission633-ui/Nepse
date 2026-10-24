/**
 * seed-admin.ts
 *
 * One-time script to create the first admin user.
 * Run with: npm run seed-admin
 *
 * Required env vars in .env.local:
 *   NEXT_PUBLIC_SUPABASE_URL
 *   SUPABASE_SERVICE_ROLE_KEY
 *   ADMIN_USERNAME
 *   ADMIN_PASSWORD
 */

import { createClient } from "@supabase/supabase-js";

async function seedAdmin() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const serviceRoleKey = process.env.SUPABASE_SERVICE_ROLE_KEY;
  const adminUsername = process.env.ADMIN_USERNAME;
  const adminPassword = process.env.ADMIN_PASSWORD;

  // Validate env vars exist (never print values)
  const missing: string[] = [];
  if (!url) missing.push("NEXT_PUBLIC_SUPABASE_URL");
  if (!serviceRoleKey) missing.push("SUPABASE_SERVICE_ROLE_KEY");
  if (!adminUsername) missing.push("ADMIN_USERNAME");
  if (!adminPassword) missing.push("ADMIN_PASSWORD");

  if (missing.length > 0) {
    console.error(`❌ Missing env vars: ${missing.join(", ")}`);
    console.error("   Add them to .env.local and try again.");
    process.exit(1);
  }

  // Validate username format
  const USERNAME_RE = /^[a-z0-9_.-]{3,24}$/;
  if (!USERNAME_RE.test(adminUsername!)) {
    console.error(
      "❌ ADMIN_USERNAME must be 3-24 chars: lowercase letters, numbers, dots, hyphens, underscores."
    );
    process.exit(1);
  }

  if (adminPassword!.length < 8) {
    console.error("❌ ADMIN_PASSWORD must be at least 8 characters.");
    process.exit(1);
  }

  const supabase = createClient(url!, serviceRoleKey!, {
    auth: { autoRefreshToken: false, persistSession: false },
  });

  // ── Pre-flight: verify tables exist ──
  const requiredTables = ["profiles", "accounts"] as const;
  for (const table of requiredTables) {
    const { error } = await supabase.from(table).select("*").limit(0);
    if (error) {
      console.error(
        `❌ Table "${table}" is not accessible (${error.message}).`
      );
      console.error(
        "   Run the SQL migrations in Supabase first (001_initial_schema.sql, then 002_audit_log_fk_fix.sql)."
      );
      process.exit(1);
    }
  }
  console.log("✓ Required tables exist.");

  const email = `${adminUsername}@nepsesim.local`;

  console.log(`\n🔧 Seeding admin user: ${adminUsername}`);
  console.log(`   Email (internal): ${email}`);

  // ── Check if auth user already exists ──
  const { data: listData } = await supabase.auth.admin.listUsers();
  const existingAuth = listData?.users?.find((u) => u.email === email);

  let userId: string;

  if (existingAuth) {
    userId = existingAuth.id;
    console.log(`   Auth user already exists: ${userId}`);
  } else {
    // Create auth user
    const { data: authData, error: authError } =
      await supabase.auth.admin.createUser({
        email,
        password: adminPassword!,
        email_confirm: true,
      });

    if (authError || !authData.user) {
      console.error("❌ Failed to create auth user:", authError?.message);
      process.exit(1);
    }

    userId = authData.user.id;
    console.log(`   Auth user created: ${userId}`);
  }

  // ── Ensure profile row exists ──
  const { data: existingProfile } = await supabase
    .from("profiles")
    .select("id")
    .eq("id", userId)
    .single();

  if (existingProfile) {
    console.log("   Profile row already exists.");
  } else {
    const { error: profileError } = await supabase.from("profiles").insert({
      id: userId,
      username: adminUsername!,
      display_name: "Admin",
      role: "admin",
      is_active: true,
      must_change_password: false,
    });

    if (profileError) {
      console.error("❌ Failed to create profile:", profileError.message);
      // Rollback: delete the auth user we just created (only if we created it)
      if (!existingAuth) {
        console.error("   Rolling back auth user...");
        await supabase.auth.admin.deleteUser(userId);
      }
      process.exit(1);
    }
    console.log("   Profile row created.");
  }

  // ── Ensure account row exists ──
  const { data: existingAccount } = await supabase
    .from("accounts")
    .select("user_id")
    .eq("user_id", userId)
    .single();

  if (existingAccount) {
    console.log("   Account row already exists.");
  } else {
    const { error: accountError } = await supabase.from("accounts").insert({
      user_id: userId,
      cash: 50000,
      starting_cash: 50000,
    });

    if (accountError) {
      console.error("❌ Failed to create account:", accountError.message);
      // Rollback: delete auth user + profile if we created them
      if (!existingAuth) {
        console.error("   Rolling back auth user...");
        await supabase.auth.admin.deleteUser(userId);
      }
      process.exit(1);
    }
    console.log("   Account row created.");
  }

  console.log(`\n✅ Admin user "${adminUsername}" is ready.`);
  console.log(
    "   You can now log in at /login with your ADMIN_USERNAME and ADMIN_PASSWORD."
  );
}

seedAdmin().catch((err) => {
  console.error("❌ Unexpected error:", err.message);
  process.exit(1);
});
