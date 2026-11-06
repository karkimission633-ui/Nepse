-- ============================================================
-- Migration 003: Collector support
-- ============================================================
-- NOT APPLIED anywhere yet; safe to edit.
-- Adds provenance/derived columns to daily_prices and a
-- collector_runs table that logs every collection attempt,
-- including the ones that produced no rows.
-- ============================================================

-- 1. Add columns to daily_prices
ALTER TABLE public.daily_prices
  ADD COLUMN IF NOT EXISTS prev_close numeric,
  ADD COLUMN IF NOT EXISTS turnover numeric,
  ADD COLUMN IF NOT EXISTS trades integer,
  ADD COLUMN IF NOT EXISTS adjustment_note text,
  ADD COLUMN IF NOT EXISTS source text,
  ADD COLUMN IF NOT EXISTS fetched_at timestamptz;

-- 2. Collector runs log
-- One row per attempted trade_date, so empty and failed days are
-- recorded instead of being silently skipped.
CREATE TABLE IF NOT EXISTS public.collector_runs (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  trade_date      date NOT NULL,
  status          text NOT NULL CHECK (status IN ('ok', 'empty', 'error', 'suspect')),
  http_status     int,
  row_count       int,
  rows_rejected   int,
  source          text,
  fetched_at      timestamptz NOT NULL DEFAULT now(),
  error           text
);

-- 3. RLS on collector_runs: admin read-only, no client writes
ALTER TABLE public.collector_runs ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Admins can read collector_runs"
  ON public.collector_runs FOR SELECT
  USING (public.is_admin());

-- No INSERT/UPDATE/DELETE policies — writes happen via service role only

-- 4. Lookups by trade date (gap checks, latest run per day)
CREATE INDEX IF NOT EXISTS collector_runs_trade_date_idx
  ON public.collector_runs (trade_date);

-- 5. Reload PostgREST schema cache
notify pgrst, 'reload schema';
