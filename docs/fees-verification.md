# Fee & Rule Verification

All values below are stored in `app_config` and reflect NEPSE/SEBON practice **as the developer understands it**. They are **UNVERIFIED** until the project owner confirms against the current official schedules.

| Key | Default Value | Source | Status |
|---|---|---|---|
| broker_commission_tiers | up to 50k: 0.40%; 50k-500k: 0.37%; 500k-2M: 0.34%; 2M-10M: 0.30%; above 10M: 0.27% | NEPSE practice | UNVERIFIED |
| broker_commission_min | Rs 10 per trade | NEPSE practice | UNVERIFIED |
| sebon_fee_pct | 0.015% of gross | SEBON | UNVERIFIED |
| dp_charge | Rs 25 (sell only) | DP practice | UNVERIFIED |
| cgt_short_pct | 7.5% on profit if held < 365 days | IRD | UNVERIFIED |
| cgt_long_pct | 5% on profit if held ≥ 365 days | IRD | UNVERIFIED |
| circuit_limit_pct | 10% vs previous close | NEPSE | UNVERIFIED |
| min_order_qty | 10 shares | NEPSE | UNVERIFIED |
| tick_size | Rs 0.10 | NEPSE | UNVERIFIED |
| settlement_days | 2 trading days (T+2) | NEPSE | UNVERIFIED |
| volume_cap_pct | 5% of the fill day's volume | Sim rule | UNVERIFIED |
| market_slippage_bps | 10 bps (against user) | Sim rule | UNVERIFIED |
| default_starting_cash | Rs 50,000 | Product decision | CONFIRMED |

**Action required:** Owner should verify each UNVERIFIED row against current NEPSE, SEBON, and IRD schedules and mark as VERIFIED or update the value.
