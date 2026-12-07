# What changed in the Paper Evidence Lab

The public baseline reviewed was `sentinuity-sovereign-systems/main` at `1ebfe6e` on 7 December 2026. Its README describes a broader research framework, runner-aware execution and SQLite contention handling in Forge intelligence, macro and ingestion. The new lab can be run on its own from `paper-evidence/`, using synthetic inputs and the Python standard library.

| Area | Existing public docs | What this update adds |
| --- | --- | --- |
| Getting started | Repository-level preflight, configuration and paper launcher | Three commands for an isolated offline demo with no provider setup |
| Database contention | Bounded SQLite contention handling in upstream services | A distinct close-evidence case. The close and outbox entry commit together, a delivery can retry, and duplicate deliveries are checked |
| Proving completeness | Post-exit evidence is part of the architecture | A runnable reconciliation report and a separate fixture that returns a failing verdict when evidence is incomplete |
| Substrate | Multi-chain workflows and wallet abstractions | An hourly fixture heatmap with coverage, signals, resolved sample size and synthetic outcomes |
| Compatibility | Guided setup for the wider framework | Preflight and machine-profile prototypes for readers to inspect and reproduce |
| Documentation | Crystalline hero and architecture overview | Updated SL artwork, a real fixture capture, an optional assistant guide and a precise scope table |

## Verification

The quickstart checks one close under a simulated evidence database lock, duplicate handling and the incomplete-run rejection. The supplied R5 implementation keeps its original evidence modules. See [provenance](docs/PROVENANCE.md) and [what was tested](docs/PARITY.md).

The 7 December owner-host R5 run ended after about 26.5 minutes of a planned 180. All four paper closes reconciled, with zero real rows. The engine blocked new entries at its loss cap. The external guard detected the breach but rejected the new run-name pattern, and the monitor sent the stop manually. The timed-run verdict was **not verified**. These host observations establish neither profitability nor modest/runner restoration.

R5.1's Idea-to-Map reel shows a separate synthetic prototype. This lab is the R5 evidence and Substrate fixture package. The newer reel's end-to-end prototype, full installer, host dashboard and runtime are outside its release scope.
