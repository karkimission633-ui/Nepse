-- ============================================================
-- NEPSE Simulator: Phase 1 Schema + RLS
-- Run this migration against your Supabase project.
-- ============================================================

-- ============================================================
-- 1. Helper function: is_admin()
-- Returns true if the calling user has role='admin' and is active.
-- SECURITY DEFINER so it can read profiles regardless of RLS.
-- ============================================================
CREATE OR REPLACE FUNCTION public.is_admin()
RETURNS boolean
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
STABLE
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.profiles
    WHERE id = auth.uid()
      AND role = 'admin'
      AND is_active = true
  );
$$;

-- ============================================================
-- 2. Core tables
-- ============================================================

-- profiles: one row per auth user
CREATE TABLE public.profiles (
  id          uuid PRIMARY KEY REFERENCES auth.users ON DELETE CASCADE,
  username    text UNIQUE NOT NULL
              CHECK (username ~ '^[a-z0-9_.-]{3,24}$'),
  display_name text,
  role        text NOT NULL DEFAULT 'user'
              CHECK (role IN ('user', 'admin')),
  is_active   boolean NOT NULL DEFAULT true,
  must_change_password boolean NOT NULL DEFAULT true,
  created_at  timestamptz NOT NULL DEFAULT now()
);

-- accounts: cash balance per user
CREATE TABLE public.accounts (
  user_id       uuid PRIMARY KEY REFERENCES public.profiles(id) ON DELETE CASCADE,
  cash          numeric NOT NULL DEFAULT 0
                CHECK (cash >= 0),
  starting_cash numeric NOT NULL DEFAULT 0
                CHECK (starting_cash >= 0)
);

-- audit_log: every admin action
CREATE TABLE public.audit_log (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  admin_id        uuid NOT NULL REFERENCES public.profiles(id),
  action          text NOT NULL,
  target_user_id  uuid REFERENCES public.profiles(id),
  details         jsonb,
  created_at      timestamptz NOT NULL DEFAULT now()
);

-- ============================================================
-- 3. Trading tables (empty schema for later phases)
-- ============================================================

-- instruments: stock symbols
CREATE TABLE public.instruments (
  symbol      text PRIMARY KEY,
  name        text,
  sector      text,
  is_active   boolean NOT NULL DEFAULT true,
  created_at  timestamptz NOT NULL DEFAULT now()
);

-- daily_prices: end-of-day OHLCV data
CREATE TABLE public.daily_prices (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  symbol      text NOT NULL REFERENCES public.instruments(symbol),
  trade_date  date NOT NULL,
  open        numeric NOT NULL,
  high        numeric NOT NULL,
  low         numeric NOT NULL,
  close       numeric NOT NULL,
  volume      bigint NOT NULL DEFAULT 0,
  created_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (symbol, trade_date)
);

-- app_config: key-value config store
CREATE TABLE public.app_config (
  key   text PRIMARY KEY,
  value jsonb NOT NULL
);

-- orders: user trade orders
CREATE TABLE public.orders (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id         uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  symbol          text NOT NULL REFERENCES public.instruments(symbol),
  side            text NOT NULL CHECK (side IN ('buy', 'sell')),
  type            text NOT NULL CHECK (type IN ('market', 'limit')),
  qty             integer NOT NULL CHECK (qty > 0),
  limit_price     numeric,
  status          text NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending', 'filled', 'partial', 'expired', 'cancelled', 'rejected')),
  reserved_cash   numeric NOT NULL DEFAULT 0,
  placed_at       timestamptz NOT NULL DEFAULT now(),
  fill_date       date,
  filled_qty      integer NOT NULL DEFAULT 0,
  fill_price      numeric,
  reason          text
);

-- lots: individual buy-lot tracking for FIFO
CREATE TABLE public.lots (
  id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id         uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  symbol          text NOT NULL REFERENCES public.instruments(symbol),
  qty_remaining   integer NOT NULL CHECK (qty_remaining >= 0),
  buy_price       numeric NOT NULL,
  buy_date        date NOT NULL,
  settles_on      date NOT NULL
);

-- trades: executed trade records with fee breakdown
CREATE TABLE public.trades (
  id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id           uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  order_id          bigint REFERENCES public.orders(id),
  symbol            text NOT NULL REFERENCES public.instruments(symbol),
  side              text NOT NULL CHECK (side IN ('buy', 'sell')),
  qty               integer NOT NULL CHECK (qty > 0),
  price             numeric NOT NULL,
  gross             numeric NOT NULL,
  broker_commission numeric NOT NULL DEFAULT 0,
  sebon_fee         numeric NOT NULL DEFAULT 0,
  dp_charge         numeric NOT NULL DEFAULT 0,
  cgt               numeric NOT NULL DEFAULT 0,
  net_cash_change   numeric NOT NULL,
  trade_date        date NOT NULL
);

-- ============================================================
-- 4. Row Level Security
-- ============================================================

-- Enable RLS on all tables
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.instruments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.daily_prices ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.app_config ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.lots ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.trades ENABLE ROW LEVEL SECURITY;

-- ---- profiles ----
-- Users can read their own profile
CREATE POLICY "Users can read own profile"
  ON public.profiles FOR SELECT
  USING (auth.uid() = id);

-- Admins can read all profiles
CREATE POLICY "Admins can read all profiles"
  ON public.profiles FOR SELECT
  USING (public.is_admin());

-- No client INSERT/UPDATE/DELETE on profiles
-- (managed by server/service-role only)

-- ---- accounts ----
-- Users can read their own account
CREATE POLICY "Users can read own account"
  ON public.accounts FOR SELECT
  USING (auth.uid() = user_id);

-- Admins can read all accounts
CREATE POLICY "Admins can read all accounts"
  ON public.accounts FOR SELECT
  USING (public.is_admin());

-- No client INSERT/UPDATE/DELETE on accounts

-- ---- audit_log ----
-- Only admins can read audit_log
CREATE POLICY "Admins can read audit_log"
  ON public.audit_log FOR SELECT
  USING (public.is_admin());

-- ---- instruments ----
-- Any authenticated user can read instruments
CREATE POLICY "Authenticated users can read instruments"
  ON public.instruments FOR SELECT
  USING (auth.role() = 'authenticated');

-- ---- daily_prices ----
-- Any authenticated user can read daily_prices
CREATE POLICY "Authenticated users can read daily_prices"
  ON public.daily_prices FOR SELECT
  USING (auth.role() = 'authenticated');

-- ---- app_config ----
-- Any authenticated user can read app_config
CREATE POLICY "Authenticated users can read app_config"
  ON public.app_config FOR SELECT
  USING (auth.role() = 'authenticated');

-- ---- orders ----
-- Users can read their own orders
CREATE POLICY "Users can read own orders"
  ON public.orders FOR SELECT
  USING (auth.uid() = user_id);

-- Admins can read all orders
CREATE POLICY "Admins can read all orders"
  ON public.orders FOR SELECT
  USING (public.is_admin());

-- ---- lots ----
-- Users can read their own lots
CREATE POLICY "Users can read own lots"
  ON public.lots FOR SELECT
  USING (auth.uid() = user_id);

-- Admins can read all lots
CREATE POLICY "Admins can read all lots"
  ON public.lots FOR SELECT
  USING (public.is_admin());

-- ---- trades ----
-- Users can read their own trades
CREATE POLICY "Users can read own trades"
  ON public.trades FOR SELECT
  USING (auth.uid() = user_id);

-- Admins can read all trades
CREATE POLICY "Admins can read all trades"
  ON public.trades FOR SELECT
  USING (public.is_admin());

-- ============================================================
-- 5. Indexes for performance
-- ============================================================
CREATE INDEX idx_daily_prices_symbol_date ON public.daily_prices (symbol, trade_date);
CREATE INDEX idx_orders_user_id ON public.orders (user_id);
CREATE INDEX idx_orders_status ON public.orders (status);
CREATE INDEX idx_lots_user_id ON public.lots (user_id);
CREATE INDEX idx_trades_user_id ON public.trades (user_id);
CREATE INDEX idx_audit_log_admin_id ON public.audit_log (admin_id);
CREATE INDEX idx_audit_log_target ON public.audit_log (target_user_id);

-- ============================================================
-- 6. Seed default config values (UNVERIFIED - see docs/fees-verification.md)
-- ============================================================
INSERT INTO public.app_config (key, value) VALUES
  ('broker_commission_tiers', '[ {"max": 50000, "rate": 0.004}, {"max": 500000, "rate": 0.0037}, {"max": 2000000, "rate": 0.0034}, {"max": 10000000, "rate": 0.003}, {"max": null, "rate": 0.0027} ]'::jsonb),
  ('broker_commission_min', '10'::jsonb),
  ('sebon_fee_pct', '0.00015'::jsonb),
  ('dp_charge', '25'::jsonb),
  ('cgt_short_pct', '0.075'::jsonb),
  ('cgt_long_pct', '0.05'::jsonb),
  ('circuit_limit_pct', '0.10'::jsonb),
  ('min_order_qty', '10'::jsonb),
  ('tick_size', '0.10'::jsonb),
  ('settlement_days', '2'::jsonb),
  ('volume_cap_pct', '0.05'::jsonb),
  ('market_slippage_bps', '10'::jsonb),
  ('default_starting_cash', '50000'::jsonb)
ON CONFLICT (key) DO NOTHING;
