-- ============================================================
-- RLS Test Script for NEPSE Simulator
-- ============================================================
-- Run this AFTER the migration and after seeding at least 2 users.
-- Execute as a Supabase SQL query (or via psql).
--
-- This script verifies that:
--   1. User A cannot read User B's data
--   2. Users cannot INSERT/UPDATE/DELETE restricted tables
--   3. Admin can read all rows
--
-- NOTE: Because RLS policies use auth.uid() and auth.role(),
--       these checks cannot be fully exercised from the SQL editor
--       (which runs as the postgres superuser, bypassing RLS).
--
--       The definitive test is to call Supabase from a browser/API
--       as an authenticated user and verify the rows returned.
--       See /docs/progress.md for the manual verification procedure.
-- ============================================================

-- Quick structural checks (these DO work from the SQL editor):

-- 1. Verify RLS is enabled on all tables
SELECT tablename, rowsecurity
FROM pg_tables
WHERE schemaname = 'public'
  AND tablename IN (
    'profiles', 'accounts', 'audit_log',
    'instruments', 'daily_prices', 'app_config',
    'orders', 'lots', 'trades'
  )
ORDER BY tablename;
-- Expected: all rows should show rowsecurity = true

-- 2. Verify policies exist
SELECT schemaname, tablename, policyname, permissive, cmd
FROM pg_policies
WHERE schemaname = 'public'
ORDER BY tablename, policyname;
-- Expected: SELECT policies for each table as defined in the migration

-- 3. Verify is_admin() function exists
SELECT routine_name, security_type
FROM information_schema.routines
WHERE routine_schema = 'public'
  AND routine_name = 'is_admin';
-- Expected: one row with security_type = 'DEFINER'

-- 4. Verify no INSERT/UPDATE/DELETE policies exist for restricted tables
SELECT tablename, policyname, cmd
FROM pg_policies
WHERE schemaname = 'public'
  AND tablename IN ('profiles', 'accounts', 'lots', 'trades')
  AND cmd IN ('INSERT', 'UPDATE', 'DELETE');
-- Expected: zero rows (no write policies = all writes denied by RLS)
