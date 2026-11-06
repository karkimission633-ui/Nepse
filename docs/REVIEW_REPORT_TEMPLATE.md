# Review Report (reviewer fills this in; the reviewer does NOT write or fix code)
Task being reviewed: (paste the supervisor's instruction)

1. VERDICT: PASS / PARTIAL / FAIL (one line why)
2. Scope check: did the change stay inside the instruction? List any file or behaviour outside it.
3. Evidence: for each command the coder ran (verify, tests), paste the real result. Mark each REPRODUCED (reviewer saw the output) or CLAIMED (only the coder said so).
4. Findings by severity (HIGH / MEDIUM / LOW): file, line if known, what is wrong, why it matters.
5. Security check: any secret, key-like string or .env content in the diff or output? service-role key in client code? client write path to cash, lots or trades? new public endpoint exposing price data?
6. Correctness check: money math, off-by-one dates, idempotency, error handling, anything that could double-process or lose data.
7. NOT VERIFIED: everything the reviewer could not check.
8. Questions for the supervisor.
