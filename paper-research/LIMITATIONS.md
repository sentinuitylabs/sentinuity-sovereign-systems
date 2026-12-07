# Limitations

- **No profitability.** No strategy has shown a positive result under executable-quote accounting, in or
  out of sample.
- **Paper is optimistic.** Paper fills never fail, never queue and never move the price.
- **Host-only code.** The engine, launcher, loss guards and dashboards are private; their behaviour is
  described here but cannot be checked from this folder.
- **Host runtime.** The 7 December 2026 host paper session ended early: the external loss guard stopped the
  unit because of a run-id allowlist issue. It booked no real trades. A fix is proposed.
- **Discovery coverage.** The host's discovery polls one page of 100 signatures every 5 s from the public RPC. On 7 Dec every
  page came back full, so older signatures in each window were skipped and many tokens were first seen through a later trade
  (median 36 s after creation, often minutes). Earlier documents called this an error rate; that was a misreading of a
  counter that counts failed on-chain transactions, not RPC errors.
- **Prototypes** use SYNTHETIC or FIXTURE data only. The idea-to-map prototype covers SOL/USDC only.
- **Platforms.** Tested on Linux x86_64 with Python 3.11–3.13. Windows and macOS untested.
- **Candidate age.** Several host components measure a candidate's age from processing timestamps (price refresh,
  qualification, latch), which can make an older candidate look new. Documented with regression tests; a fix is proposed,
  not installed.
- **Historical figures.** Mid-2026 session results were based on observational marks or summaries without
  source data and cannot be reproduced; they are not quoted as results.
- `services/exit_quote_gate.py` includes host quote-gating helpers copied unchanged; they are not
  exercised by the quickstart beyond the evidence functions.
