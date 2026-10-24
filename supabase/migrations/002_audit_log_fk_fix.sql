-- ============================================================
-- Migration 002: Fix audit_log FK for user deletion
-- ============================================================
-- Problem: audit_log.target_user_id references profiles(id) with
-- default ON DELETE NO ACTION. Deleting a user who appears in
-- audit_log entries would fail with a FK violation.
--
-- Fix: Change to ON DELETE SET NULL so the audit row is preserved
-- with target_user_id = NULL after the user is deleted.
--
-- Note: admin_id is intentionally left as NOT NULL / NO ACTION.
-- Admin accounts should be disabled, never deleted, to preserve
-- the audit trail.
-- ============================================================

ALTER TABLE public.audit_log
  DROP CONSTRAINT IF EXISTS audit_log_target_user_id_fkey;

ALTER TABLE public.audit_log
  ADD CONSTRAINT audit_log_target_user_id_fkey
    FOREIGN KEY (target_user_id)
    REFERENCES public.profiles(id)
    ON DELETE SET NULL;

-- Reload PostgREST schema cache so new constraints are visible immediately
NOTIFY pgrst, 'reload schema';
