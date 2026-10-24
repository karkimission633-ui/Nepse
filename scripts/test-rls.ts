/**
 * scripts/test-rls.ts
 *
 * Automated RLS isolation test. Creates two temporary users via the
 * service-role client and verifies that RLS blocks cross-user access,
 * write attempts, and unauthenticated reads.
 *
 * Run: npm run test-rls
 */

import { createClient } from "@supabase/supabase-js";
import crypto from "node:crypto";

// ---------------------------------------------------------------------------
// Config from env
// ---------------------------------------------------------------------------
const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL!;
const ANON_KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!;
const SERVICE_ROLE_KEY = process.env.SUPABASE_SERVICE_ROLE_KEY!;

if (!SUPABASE_URL || !ANON_KEY || !SERVICE_ROLE_KEY) {
  console.error("Missing env vars. Run with: npx tsx --env-file=.env.local scripts/test-rls.ts");
  process.exit(1);
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
const admin = createClient(SUPABASE_URL, SERVICE_ROLE_KEY, {
  auth: { autoRefreshToken: false, persistSession: false },
});

function randomId() {
  return crypto.randomBytes(4).toString("hex");
}

/** Create an anon-key client and sign in, returning the authenticated client. */
async function anonSignIn(email: string, password: string) {
  const client = createClient(SUPABASE_URL, ANON_KEY, {
    auth: { autoRefreshToken: false, persistSession: false },
  });
  const { error } = await client.auth.signInWithPassword({ email, password });
  if (error) throw new Error(`Sign-in failed for ${email}: ${error.message}`);
  return client;
}

let passed = 0;
let failed = 0;

function check(name: string, ok: boolean) {
  if (ok) {
    console.log(`  PASS  ${name}`);
    passed++;
  } else {
    console.log(`  FAIL  ${name}`);
    failed++;
  }
}

// ---------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------
async function main() {
  const tag = randomId();
  const usernameA = `rlstest-a-${tag}`;
  const usernameB = `rlstest-b-${tag}`;
  const passwordA = `Pass-${crypto.randomBytes(8).toString("hex")}`;
  const passwordB = `Pass-${crypto.randomBytes(8).toString("hex")}`;
  const emailA = `${usernameA}@nepsesim.local`;
  const emailB = `${usernameB}@nepsesim.local`;

  let userIdA: string | undefined;
  let userIdB: string | undefined;

  try {
    // ----- Create two temp users (service-role) -----
    console.log("Creating temp users...");

    const { data: authA, error: errA } = await admin.auth.admin.createUser({
      email: emailA, password: passwordA, email_confirm: true,
    });
    if (errA || !authA.user) throw new Error(`Create user A failed: ${errA?.message}`);
    userIdA = authA.user.id;

    const { data: authB, error: errB } = await admin.auth.admin.createUser({
      email: emailB, password: passwordB, email_confirm: true,
    });
    if (errB || !authB.user) throw new Error(`Create user B failed: ${errB?.message}`);
    userIdB = authB.user.id;

    // Insert profiles
    const { error: pErrA } = await admin.from("profiles").insert({
      id: userIdA, username: usernameA, display_name: usernameA, role: "user", is_active: true, must_change_password: false,
    });
    if (pErrA) throw new Error(`Profile A: ${pErrA.message}`);

    const { error: pErrB } = await admin.from("profiles").insert({
      id: userIdB, username: usernameB, display_name: usernameB, role: "user", is_active: true, must_change_password: false,
    });
    if (pErrB) throw new Error(`Profile B: ${pErrB.message}`);

    // Insert accounts
    const { error: aErrA } = await admin.from("accounts").insert({
      user_id: userIdA, cash: 50000, starting_cash: 50000,
    });
    if (aErrA) throw new Error(`Account A: ${aErrA.message}`);

    const { error: aErrB } = await admin.from("accounts").insert({
      user_id: userIdB, cash: 50000, starting_cash: 50000,
    });
    if (aErrB) throw new Error(`Account B: ${aErrB.message}`);

    // ----- Sign in as each user -----
    const clientA = await anonSignIn(emailA, passwordA);
    const clientB = await anonSignIn(emailB, passwordB);

    // ===================================================================
    // SECTION 1: Cross-user isolation (user A cannot see user B)
    // ===================================================================
    console.log("\n--- Cross-user isolation (A reading B) ---");

    // profiles: A should see only own
    const { data: profFromA } = await clientA.from("profiles").select("id").eq("id", userIdB);
    check("A cannot read B's profile", (profFromA ?? []).length === 0);

    // accounts: A should see only own
    const { data: acctFromA } = await clientA.from("accounts").select("user_id").eq("user_id", userIdB);
    check("A cannot read B's account", (acctFromA ?? []).length === 0);

    // orders: (empty table but policy still enforced)
    const { data: ordersFromA } = await clientA.from("orders").select("id").eq("user_id", userIdB);
    check("A cannot read B's orders", (ordersFromA ?? []).length === 0);

    // lots
    const { data: lotsFromA } = await clientA.from("lots").select("id").eq("user_id", userIdB);
    check("A cannot read B's lots", (lotsFromA ?? []).length === 0);

    // trades
    const { data: tradesFromA } = await clientA.from("trades").select("id").eq("user_id", userIdB);
    check("A cannot read B's trades", (tradesFromA ?? []).length === 0);

    // audit_log: normal user should get zero rows
    const { data: auditFromA } = await clientA.from("audit_log").select("id");
    check("A cannot read audit_log", (auditFromA ?? []).length === 0);

    // ===================================================================
    // SECTION 2: Write attempts that should fail
    // ===================================================================
    console.log("\n--- Write attempts (should all fail or affect 0 rows) ---");

    // INSERT into accounts
    const { error: insAcctErr } = await clientA.from("accounts").insert({
      user_id: userIdA, cash: 999999, starting_cash: 999999,
    });
    check("A cannot INSERT into accounts", !!insAcctErr);

    // UPDATE own account cash
    const { data: updAcctData, error: updAcctErr } = await clientA
      .from("accounts").update({ cash: 999999 }).eq("user_id", userIdA).select("cash");
    // Verify with admin that cash didn't change
    const { data: realAcct } = await admin.from("accounts").select("cash").eq("user_id", userIdA).single();
    const cashUnchanged = realAcct && Number(realAcct.cash) === 50000;
    check("A cannot UPDATE own account cash",
      (!!updAcctErr || (updAcctData ?? []).length === 0) && cashUnchanged === true);

    // INSERT into trades
    const { error: insTradeErr } = await clientA.from("trades").insert({
      user_id: userIdA, symbol: "FAKE", side: "buy", qty: 10, price: 100, gross: 1000, net_cash_change: -1000, trade_date: "2026-01-01",
    });
    // Check with admin
    const { data: adminTrades } = await admin.from("trades").select("id").eq("user_id", userIdA);
    check("A cannot INSERT into trades", !!insTradeErr && (adminTrades ?? []).length === 0);

    // INSERT into lots
    const { error: insLotErr } = await clientA.from("lots").insert({
      user_id: userIdA, symbol: "FAKE", qty_remaining: 10, buy_price: 100, buy_date: "2026-01-01", settles_on: "2026-01-03",
    });
    const { data: adminLots } = await admin.from("lots").select("id").eq("user_id", userIdA);
    check("A cannot INSERT into lots", !!insLotErr && (adminLots ?? []).length === 0);

    // UPDATE own profile role to admin
    const { data: updRoleData, error: updRoleErr } = await clientA
      .from("profiles").update({ role: "admin" }).eq("id", userIdA).select("role");
    const { data: realProfile } = await admin.from("profiles").select("role").eq("id", userIdA).single();
    const roleUnchanged = realProfile && realProfile.role === "user";
    check("A cannot UPDATE own role to admin",
      (!!updRoleErr || (updRoleData ?? []).length === 0) && roleUnchanged === true);

    // ===================================================================
    // SECTION 3: User A CAN read own data + public tables
    // ===================================================================
    console.log("\n--- Allowed reads (should succeed) ---");

    const { data: ownProfile } = await clientA.from("profiles").select("id").eq("id", userIdA);
    check("A can read own profile", (ownProfile ?? []).length === 1);

    const { data: ownAccount } = await clientA.from("accounts").select("user_id").eq("user_id", userIdA);
    check("A can read own account", (ownAccount ?? []).length === 1);

    // instruments and daily_prices – might be empty but should not error
    const { error: instErr } = await clientA.from("instruments").select("symbol").limit(1);
    check("A can read instruments (authenticated)", !instErr);

    const { error: dpErr } = await clientA.from("daily_prices").select("id").limit(1);
    check("A can read daily_prices (authenticated)", !dpErr);

    // ===================================================================
    // SECTION 4: Signed-out (anon) client should read nothing user-scoped
    // ===================================================================
    console.log("\n--- Signed-out anon client ---");

    const anonClient = createClient(SUPABASE_URL, ANON_KEY, {
      auth: { autoRefreshToken: false, persistSession: false },
    });

    const tables = ["profiles", "accounts", "orders", "lots", "trades", "audit_log", "daily_prices"] as const;
    for (const table of tables) {
      const { data, error: tblErr } = await anonClient.from(table).select("*").limit(1);
      const blocked = !!tblErr || (data ?? []).length === 0;
      check(`Anon cannot read ${table}`, blocked);
    }

    // ===================================================================
    // Summary
    // ===================================================================
    console.log(`\n=== RLS Test Summary: ${passed} passed, ${failed} failed ===`);

  } finally {
    // ----- Cleanup: always delete temp users -----
    console.log("\nCleaning up temp users...");
    if (userIdA) {
      await admin.from("accounts").delete().eq("user_id", userIdA);
      await admin.from("profiles").delete().eq("id", userIdA);
      await admin.auth.admin.deleteUser(userIdA);
    }
    if (userIdB) {
      await admin.from("accounts").delete().eq("user_id", userIdB);
      await admin.from("profiles").delete().eq("id", userIdB);
      await admin.auth.admin.deleteUser(userIdB);
    }
    console.log("Cleanup done.");
  }

  process.exit(failed > 0 ? 1 : 0);
}

main().catch((err) => {
  console.error("Fatal:", err.message);
  process.exit(1);
});
