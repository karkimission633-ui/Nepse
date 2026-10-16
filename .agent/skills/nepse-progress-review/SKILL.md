---
name: nepse-progress-review
description: Verification and progress-tracking protocol for the NEPSE simulator build. Use at the END of every phase or feature, before telling the human anything is done, whenever asked for status or progress, after fixing a bug, and before moving to the next phase. Forces evidence-based checkpoints instead of "it should work" claims.
---

# Progress Review Protocol

## Core rule
**Nothing is "done" until it has been run and the output is shown.** "Implemented" and "verified" are different words; never merge them. If something could not be tested, say "NOT VERIFIED" and why.

## Progress log: `/docs/progress.md`
Create it in phase 1 and update it at every checkpoint. Newest entry on top.
```
## Phase N: <name>  |  <date>  |  Status: PASSED | PARTIAL | FAILED
Built:        <short list of what exists now>
Verified:     <each check, with the command run and the key output line>
NOT verified: <anything untested and why>
Known issues: <bugs, shortcuts, TODOs, things faked or hard-coded>
Decisions:    <non-obvious choices, also copied to /docs/decisions.md>
Needs human:  <keys, secrets, confirmations, manual checks>
```

## Checkpoint procedure (run in order)
1. **Re-read** the relevant skill's checklist and tick each item honestly.
2. **Run the code, do not just read it:** `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`; for the collector `pytest` and a dry run. Paste the actual pass/fail summary.
3. **Exercise the feature as a user would** (browser or scripted requests). For UI, check both themes at 360px and 1440px.
4. **Try to break it:** wrong password, two users touching the same data, empty inputs, market-closed state, duplicate runs.
5. **Security sweep:** search the build and repo for `SERVICE_ROLE`, secrets, and `NEXT_PUBLIC_` misuse; confirm RLS blocks cross-user access.
6. **Write the log entry**, then give the human a report in the format below.

## Report format to the human (keep it short)
```
PHASE N: PASSED / PARTIAL / FAILED
Verified (with evidence): ...
NOT verified: ...
Known issues / shortcuts: ...
What I need from you: ...
Next phase proposal: ...  (wait for approval)
```

## Per-phase gates (all must be true to mark PASSED)
| Phase | Gate |
|---|---|
| 1 Schema, auth, admin | Admin creates user; user logs in; user gets 404 on `/admin`; user A cannot read user B via client; disabled user is blocked; audit row written |
| 2 Collector | 5 symbols x 3 dates match nepalstock.com; no weekend rows; rerun makes no duplicates; resume after interrupt works; cron workflow runs once manually |
| 3 Market pages | Chart renders real data; "data as of" date correct; symbol search works; empty/loading/error states exist |
| 4 Trading engine | All listed unit tests green; fee examples hand-calculated and matched (show the arithmetic); `process_orders` twice is a no-op |
| 5 Portfolio | Portfolio value equals sum of lots x close; realized P&L matches trades; fees and tax shown separately |
| 6 Admin features | Every admin action works and is audited; typed-confirmation on delete; reset balance cancels open orders |
| 7 Polish | Both themes, 360px and 1440px, keyboard navigation, no console errors, Lighthouse accessibility run reported |

## Independent spot checks (the human can run these too)
- Place a buy of 10 shares of one symbol, then hand-calculate: gross, commission tier, SEBON fee, resulting cash. Compare to the app.
- Buy then try to sell immediately: must be blocked by T+2.
- Disable a user mid-order: reservation released.
Include these worked examples in the log so the human can repeat them.

## Honesty rules
- Never mark a gate PASSED from reading code alone.
- Report failing tests and shortcuts first, not last.
- If a requirement was skipped, changed, or simplified, say so explicitly even if it works.
- If stuck after two failed attempts at the same problem, stop, summarize what was tried, and ask the human.
- Do not delete or weaken a test to make it pass. Fix the code, or explain why the test itself is wrong.

## Regression rule
At each new phase, rerun ALL earlier gates quickly (`npm test` plus the phase 1 auth checks). Record any regression in the log before continuing.
