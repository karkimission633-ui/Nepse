-- ============================================================
-- Migration 003: Collector support
-- ============================================================
-- Adds extra columns to daily_prices for richer OHLCV data,
-- and a collector_runs table to track each collection run.
-- ============================================================

-- 1. Add columns to daily_prices
ALTER TABLE public.daily_prices
  ADD COLUMN IF NOT EXISTS prev_close numeric,
  ADD COLUMN IF NOT EXISTS turnover numeric,
  ADD COLUMN IF NOT EXISTS trades integer,
  ADD COLUMN IF NOT EXISTS adjustment_note text;

-- 2. Collector runs log
CREATE TABLE IF NOT EXISTS public.collector_runs (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  run_date        date NOT NULL,
  status          text NOT NULL CHECK (status IN ('success', 'partial', 'failed')),
  symbols_fetched integer NOT NULL DEFAULT 0,
  rows_upserted   integer NOT NULL DEFAULT 0,
  rows_rejected   integer NOT NULL DEFAULT 0,
  error           text,
  created_at      timestamptz NOT NULL DEFAULT now()
);

-- 3. RLS on collector_runs: admin read-only, no client writes
ALTER TABLE public.collector_runs ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Admins can read collector_runs"
  ON public.collector_runs FOR SELECT
  USING (public.is_admin());

-- No INSERT/UPDATE/DELETE policies — writes happen via service-role only

-- 4. Reload PostgREST schema cache
NOTIFY pgrst, 'reload schema';
