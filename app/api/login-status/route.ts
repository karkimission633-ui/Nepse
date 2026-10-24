import { createAdminClient } from "@/lib/supabase/admin";
import { NextRequest, NextResponse } from "next/server";

/**
 * POST /api/login-status
 * After a failed sign-in, the client can check whether the account is disabled.
 * Returns only { disabled: boolean }. Never leaks other account info.
 */
export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const username: unknown = body?.username;

    if (typeof username !== "string" || username.length === 0) {
      return NextResponse.json({ disabled: false });
    }

    const admin = createAdminClient();

    const { data } = await admin
      .from("profiles")
      .select("disabled")
      .eq("username", username.trim().toLowerCase())
      .maybeSingle();

    return NextResponse.json({ disabled: data?.disabled === true });
  } catch {
    // On any error, return non-disabled so the generic login error shows
    return NextResponse.json({ disabled: false });
  }
}
