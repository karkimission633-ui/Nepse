/**
 * check-db.ts
 *
 * Verifies that all required tables exist and checks the
 * audit_log.target_user_id FK constraint.
 *
 * Run with: npm run check-db
 *
 * Required env vars in .env.local:
 *   NEXT_PUBLIC_SUPABASE_URL
 *   SUPABASE_SERVICE_ROLE_KEY
 */

import { createClient } from "@supabase/supabase-js";

const REQUIRED_TABLES = [
  "profiles",
  "accounts",
  "audit_log",
  "orders",
  "lots",
  "trades",
  "app_config",
  "daily_prices",
  "instruments",
] as const;

async function checkDb() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const serviceRoleKey = process.env.SUPABASE_SERVICE_ROLE_KEY;

  if (!url || !serviceRoleKey) {
    console.error(
      "❌ Missing env vars: NEXT_PUBLIC_SUPABASE_URL and/or SUPABASE_SERVICE_ROLE_KEY"
    );
    process.exit(1);
  }

  const supabase = createClient(url, serviceRoleKey, {
    auth: { autoRefreshToken: false, persistSession: false },
  });

  console.log("Checking tables...\n");

  let allOk = true;
  for (const table of REQUIRED_TABLES) {
    const { error } = await supabase.from(table).select("*").limit(0);
    const status = error ? "MISSING" : "OK";
    if (error) allOk = false;
    console.log(`  ${table.padEnd(16)} ${status}`);
  }

  // ── Check audit_log.target_user_id FK constraint ──
  console.log("\nChecking audit_log.target_user_id FK...");

  const { data: fkRows, error: fkError } = await supabase.rpc("check_fk_delete_rule" as never);

  if (fkError) {
    // The RPC doesn't exist — fall back to a direct query on information_schema
    // via the PostgREST-exposed tables. PostgREST doesn't expose information_schema
    // so we can't check this from the client.
    console.log(
      "  ⚠ Cannot verify FK delete rule via PostgREST (no access to information_schema)."
    );
    console.log(
      "  Run this in the Supabase SQL Editor to verify:"
    );
    console.log(
      `    SELECT rc.delete_rule`
    );
    console.log(
      `    FROM information_schema.referential_constraints rc`
    );
    console.log(
      `    JOIN information_schema.table_constraints tc ON rc.constraint_name = tc.constraint_name`
    );
    console.log(
      `    WHERE tc.table_name = 'audit_log'`
    );
    console.log(
      `      AND rc.constraint_name = 'audit_log_target_user_id_fkey';`
    );
    console.log(
      `    -- Expected: SET NULL`
    );
  } else {
    // RPC returned data (unlikely unless we created it)
    const row = Array.isArray(fkRows) ? fkRows[0] : fkRows;
    if (row?.delete_rule === "SET NULL") {
      console.log("  audit_log.target_user_id FK ON DELETE SET NULL ✓");
    } else {
      console.log(
        `  ⚠ audit_log.target_user_id FK delete rule: ${row?.delete_rule ?? "unknown"}`
      );
    }
  }

  console.log(allOk ? "\n✅ All tables OK." : "\n❌ Some tables are missing. Run migrations first.");
  process.exit(allOk ? 0 : 1);
}

checkDb().catch((err) => {
  console.error("❌ Unexpected error:", err.message);
  process.exit(1);
});
