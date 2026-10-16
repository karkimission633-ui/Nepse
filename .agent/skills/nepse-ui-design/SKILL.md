---
name: nepse-ui-design
description: Visual design system and page specs for the NEPSE simulator. Use whenever building or changing any UI: layout, colors, dark and light mode, typography, charts, tables, order ticket, dashboard, admin screens, empty states, or mobile layout. Also use when the interface looks generic, templated or AI-made and needs to feel like a real, human-designed trading product.
---

# NEPSE Simulator UI Design

## Feel
A real trading product built by a careful human: dense but calm, numbers first, almost no decoration. Think "broker platform", not "SaaS landing page". Take PRINCIPLES from real products; do not copy their logos, assets, or exact layouts.

## Inspiration (principles to learn)
- **Zerodha Kite:** compact watchlist, tabular numbers, restrained color, speed of scanning.
- **Groww:** friendly clarity for beginners, plain language, clean onboarding of concepts.
- **TradingView:** chart-first stock pages, crisp candlesticks, subtle crosshair.
- **Robinhood:** portfolio hero (value + day change), generous whitespace on mobile.
- **Interactive Brokers / Bloomberg Terminal:** professional order ticket, dense data tables.
- Optional extra references: Binance and Upstox for market movers and heatmaps.

## Anti-patterns to avoid (these make it look AI-made)
- Purple/blue gradients, glassmorphism, glowing cards, emoji as icons, stock photos
- Every section in a rounded card with a drop shadow; identical card grids
- Centered hero text and marketing copy inside the app
- Lorem-ipsum-feeling placeholder text; fake testimonials; generic "Welcome back!" blocks
- Inconsistent spacing. Use a 4px grid (4, 8, 12, 16, 24, 32).

## Design tokens (CSS variables, switch via `data-theme` / next-themes, default follows system)
```
Light:  bg #F7F8FA  surface #FFFFFF  border #E3E6EB  text #14181F  muted #5B6472
        up #0E8A4F  down #D6342C  accent #2F5BEA  warn #B7791F
Dark:   bg #0E1116  surface #151A21  border #252C36  text #E6EAF0  muted #8B95A5
        up #2FBF71  down #F0524A  accent #5B8CFF  warn #E0A840
```
Never pure #000 or #FFF backgrounds. Check WCAG AA contrast for text on both themes.
Up/down must never rely on color alone: add arrow glyph or +/- sign.

## Typography
- UI: Inter (or system UI stack). Numbers: `font-variant-numeric: tabular-nums` everywhere prices appear, right-aligned in tables.
- Sizes: 12 (table/meta), 14 (body), 16, 20, 28 (portfolio value). Few weights: 400, 500, 600.

## Formatting rules
- Currency: `Rs 1,23,456.00` Nepali/Indian digit grouping (`Intl.NumberFormat('en-IN')`). Prices 2 decimals; quantities integers.
- Dates: AD by default (`16 Oct 2026`); keep a helper so Bikram Sambat can be added later.
- Percent: signed, 2 decimals, coloured with arrow.
- Always show "As of <last data date> close" near prices. Show a banner when data is older than the last trading day, and a "Market closed" state outside 11:00 to 15:00 Sun to Thu (Nepal time).

## Pages (user app)
1. **Login:** minimal, centered form, product name, one line of purpose. No marketing.
2. **Dashboard:** portfolio value, day P&L, cash, total P&L vs starting balance; holdings table; open orders; small NEPSE index/market-movers strip.
3. **Market:** searchable symbol table (LTP/close, change %, volume, sector filter), top gainers/losers, sector tabs.
4. **Stock detail:** candlestick chart (lightweight-charts) with 1M/3M/6M/1Y/ALL and volume; key stats (open, high, low, prev close, volume, 52-week range); **order ticket** on the right (desktop) or bottom sheet (mobile).
5. **Order ticket:** Buy/Sell toggle, Market/Limit, qty, price, then a live **cost breakdown** (gross, commission, SEBON, DP, estimated tax on sell) and cash after. Confirm step. Plain-language rejection messages.
6. **Orders & trades:** tabs Open / History; every fee component visible per trade.
7. **Portfolio analytics:** equity curve, realized vs unrealized, "fees and tax paid" and "result without fees" comparison.
8. **Learn hints (light):** small "?" tooltips explaining circuit limit, T+2, lot size, CGT where they first appear.

## Admin app (`/admin`, visually distinct)
Persistent top strip labelled "ADMIN" in the accent warning colour so it is never confused with the user app. Dense tables: users (status, balance, last login), user detail (portfolio, orders, trades), forms for create/reset/set balance, activity log. Destructive actions use a confirmation dialog with typed confirmation.

## States and quality
- Every list has loading skeleton, empty state (with a useful next action) and error state.
- Keyboard accessible; focus rings visible; table rows readable at 14px.
- Mobile first-class: bottom nav (Dashboard, Market, Orders, Profile); tables collapse to two-line rows; order ticket as bottom sheet. Test at 360px width.
- Respect `prefers-reduced-motion`; motion only for feedback (150 to 200ms), never decoration.

## Definition of done for any screen
Looks correct in both themes at 360px and 1440px; numbers aligned; no layout shift when prices load; no console errors.
