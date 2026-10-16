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

import "dotenv/config";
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

  const email = `${adminUsername}@nepsesim.local`;

  console.log(`\n🔧 Creating admin user: ${adminUsername}`);
  console.log(`   Email (internal): ${email}`);

  // Check if admin already exists
  const { data: existingProfile } = await supabase
    .from("profiles")
    .select("id")
    .eq("username", adminUsername!)
    .single();

  if (existingProfile) {
    console.log("⚠️  Admin user already exists. Skipping.");
    process.exit(0);
  }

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

  const userId = authData.user.id;
  console.log(`   Auth user created: ${userId}`);

  // Insert profile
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
    // Rollback
    await supabase.auth.admin.deleteUser(userId);
    process.exit(1);
  }

  // Insert account (admin gets default balance too)
  const { error: accountError } = await supabase.from("accounts").insert({
    user_id: userId,
    cash: 50000,
    starting_cash: 50000,
  });

  if (accountError) {
    console.error("❌ Failed to create account:", accountError.message);
    await supabase.auth.admin.deleteUser(userId);
    process.exit(1);
  }

  console.log(`\n✅ Admin user "${adminUsername}" created successfully.`);
  console.log(
    "   You can now log in at /login with your ADMIN_USERNAME and ADMIN_PASSWORD."
  );
}

seedAdmin().catch((err) => {
  console.error("❌ Unexpected error:", err.message);
  process.exit(1);
});
