---
name: nepse-trading-engine
description: Rules, schema and algorithms for simulated order execution, fees, taxes, settlement and portfolio math in the NEPSE simulator. Use whenever the task involves placing orders, filling orders, buy/sell logic, commissions, capital gains tax, T+2 settlement, holdings, P&L, cash balance, or the nightly order-processing job.
---

# NEPSE Trading Engine

## Model
Price-taker, end-of-day. Users place orders any time; orders are filled by `process_orders(trade_date)` after that day's prices are imported. An order is only eligible for a trading day that comes AFTER it was placed (no filling at prices that already happened).

## All numbers below are CONFIG, not constants
Store in `app_config`. Defaults reflect NEPSE practice as the author understands it; **create `/docs/fees-verification.md` listing each value and mark it "UNVERIFIED"; the human will confirm against current NEPSE/SEBON schedules.** Do not claim they are verified.

| Key | Default |
|---|---|
| broker_commission_tiers | up to 50k: 0.40%; 50k-500k: 0.37%; 500k-2M: 0.34%; 2M-10M: 0.30%; above 10M: 0.27% |
| broker_commission_min | Rs 10 per trade |
| sebon_fee_pct | 0.015% of gross |
| dp_charge | Rs 25, applied on sell only |
| cgt_short_pct | 7.5% on profit if held < 365 days |
| cgt_long_pct | 5% on profit if held >= 365 days |
| circuit_limit_pct | 10% vs previous close |
| min_order_qty | 10 |
| tick_size | 0.10 |
| settlement_days | 2 trading days (T+2) |
| volume_cap_pct | 5% of the fill day's volume |
| market_slippage_bps | 10 (against the user) |
| default_starting_cash | 50000 |

## Order types (v1)
- **Market:** fills at next trading day's OPEN adjusted by slippage (buy: higher, sell: lower).
- **Limit:** buy fills if day `low <= limit`; price = `min(limit, open)`. Sell fills if day `high >= limit`; price = `max(limit, open)`.
- Orders expire at end of the fill day if unfilled (status `expired`). No GTC in v1.

## Validation at placement (reject with a clear message)
- User active, symbol active, qty >= min_order_qty
- Limit price within circuit band of last known close, on tick size
- BUY: `cash_available >= qty * price_estimate + estimated_fees` (reserve this cash; release on cancel/expire/fill adjust)
- SELL: user has enough **settled** quantity (not in T+2 window, not already committed to another open sell)
- No shorting, no margin, no leverage in v1

## Fill algorithm per order (inside one DB transaction)
1. Determine eligible price per rules above; if none, status `expired`.
2. Apply volume cap: `fill_qty = min(qty, floor(volume * volume_cap_pct))`; remainder cancelled. If `fill_qty` is 0, status `rejected` with reason.
3. Compute gross, broker commission (tiered, with minimum), SEBON fee, DP charge (sell).
4. BUY: create a `lot` (qty, buy_price, buy_date, settles_on = buy_date + 2 trading days). Cash -= gross + fees (release reservation).
5. SELL: consume lots FIFO among settled lots. For each consumed lot compute profit = `(sell_price - buy_price) * qty - allocated fees`. CGT = rate by holding period x max(profit, 0). Losses give no refund and no carry-forward in v1.
6. Write `trades` row with every fee component stored separately. Update cash. Write order status.

Trading days: use distinct `trade_date`s from `daily_prices`; for future dates skip Fri/Sat as an approximation.

## Schema (create in migrations)
- `accounts(user_id pk, cash numeric, starting_cash numeric)`
- `orders(id, user_id, symbol, side, type, qty, limit_price, status, reserved_cash, placed_at, fill_date, filled_qty, fill_price, reason)`
- `lots(id, user_id, symbol, qty_remaining, buy_price, buy_date, settles_on)`
- `trades(id, user_id, order_id, symbol, side, qty, price, gross, broker_commission, sebon_fee, dp_charge, cgt, net_cash_change, trade_date)`
- `app_config(key pk, value jsonb)`
- `holdings` is a VIEW over `lots` (qty, average cost, settled vs unsettled qty).

## Portfolio math
- Market value = qty x latest close. Unrealized P&L = value - cost basis (cost includes buy fees).
- Realized P&L from `trades` net of all fees and CGT.
- Show fees paid and tax paid as their own lines. This is the main lesson for beginners: show "what you would have made without fees" next to the real result.

## Required unit tests (write BEFORE the engine)
- Commission tier boundaries (49,999 / 50,000 / 50,001 etc.) and minimum Rs 10
- Limit order fill price when open gaps through the limit
- Volume cap partial fill
- Cannot sell unsettled lots; T+2 settlement across a weekend
- FIFO across two lots with different holding periods (CGT 7.5% vs 5%)
- Loss trade pays no CGT
- Reserved cash released correctly on expiry and partial fill
- Running `process_orders` twice for a date changes nothing the second time (idempotent)

## Never
- Never let client code update `accounts.cash`, `lots`, or `trades`. Place orders through a server action calling a SQL function; fills only via `process_orders`.
- Never use floating point for money.
