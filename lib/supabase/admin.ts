import { createClient } from "@supabase/supabase-js";

/**
 * Supabase ADMIN client using the service-role key.
 * 
 * ⚠️  SERVER-ONLY. Never import this file from client components or files
 *    that reach the browser. The service-role key bypasses RLS.
 * 
 * Used for: admin operations, seed scripts, and server-side mutations
 * that need to bypass row-level security.
 */
export function createAdminClient() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const serviceRoleKey = process.env.SUPABASE_SERVICE_ROLE_KEY;

  if (!url || !serviceRoleKey) {
    throw new Error(
      "Missing NEXT_PUBLIC_SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY. " +
      "Check your .env.local file."
    );
  }

  return createClient(url, serviceRoleKey, {
    auth: {
      autoRefreshToken: false,
      persistSession: false,
    },
  });
}
