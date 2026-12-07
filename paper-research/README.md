<p align="center"><img src="docs/images/sentinuity-labs-mark.png" alt="Sentinuity Labs mark: a gold crystalline S inside a hexagonal frame on a dark background" width="360"></p>

# Sentinuity v2.3.0 — Paper Research Infrastructure, Execution Evidence and Reproducible Simulation (proposed)

**Paper trading research only. This folder cannot place, sign or submit a trade.** It contains no trading
engine, no order or signing code, no credentials, no wallet identifiers and no real market data. Every
database it touches is synthetic and is created by the quickstart on your machine.

Working question: **"What can we prove at the end of a paper run?"**

## What Sentinuity is, and is not

Sentinuity is a personal research project that studies automated strategies on Solana in **paper mode**:
simulated positions, booked only against prices that could actually have been traded. It is built in
public so that the methods (evidence, price truth, reproducibility) can be checked by anyone.

It is **not** a product, a service, a signal feed, a fund or financial advice. It is not available to buy
or subscribe to. It does not claim to be profitable: see [Why profitability is not claimed](#why-profitability-is-not-claimed).

![Architecture: on the left, the contents of this release (evidence integrity, verification, prototypes and synthetic demo databases); on the right, dashed boxes for the private host engine, which is described but not shipped](docs/images/architecture.png)

## What is new since the previous public release (v2.2.0 and the rc1 merge, July 2026)

The previous public state of this repository is the July 2026 "runner-aware oracle" release. Everything
below lives in this new `paper-research/` folder; no existing file in the repository is changed.

| Advancement | Where | Status |
| --- | --- | --- |
| One evidence record per paper close: the close and its evidence intent commit in one transaction; delivery is at-least-once with an idempotent write, so each close ends with exactly one evidence row | `services/evidence_outbox.py` | **Implemented and tested** (quickstart 1a–1f, 2; crash-recovery tests C1–C5 with killed processes and concurrent deliverers) |
| Evidence tables and duplicate-safe evidence writes | `services/exit_quote_gate.py` | **Implemented and tested** |
| Read-only run reconciliation: PASS only if every close has evidence | `tools/evidence_reconcile.py` | **Implemented and tested** (quickstart 1f, 3) |
| Offline quickstart on synthetic data, 12 pass/fail checks | `quickstart.py` | **Implemented and tested** |
| Test runner that cannot silently pass (self-tested) | `tests/run_all.py` | **Implemented and tested** |
| Crash-recovery tests for the evidence outbox | `tests/test_outbox_crash_recovery.py` | **Implemented and tested** (9 checks) |
| Content gate: forbidden files, signer/order code, secrets and identifiers, with a planted-file negative control | `release_check.py` | **Implemented and tested** |
| Same evidence outbox inside the private paper engine | host only | **Implemented, not runtime-validated in public** (host suites passed; the 7 Dec host paper session ended early) |
| Executable entry truth, $5 session loss cap | host only | **Implemented, not runtime-validated in public** (the cap fired correctly on 7 Dec) |
| Session baseline across restarts | host only | **Implemented, defect found** (falls back to the engine-start baseline if the run manifest is missing; repair proposed for review) |
| Idea to map: a shared trade idea captured, frozen, replayed on paper against a matched benchmark and placed on a day-by-hour map | `prototypes/idea_to_map/` | **Prototype** (SYNTHETIC SOL/USDC data only) |
| Substrate heatmap | `prototypes/substrate_heatmap/` | **Prototype** (FIXTURE data only) |
| Compatibility scan, installer preflight scanner, public setup register schema | `prototypes/` | **Prototype** |
| Early-entry shadow book and provider reliability changes | [ROADMAP.md](ROADMAP.md) | **Experimental / planned** (not built) |
| Multi-strategy dashboard and side-by-side shadow books | [ROADMAP.md](ROADMAP.md) | **Planned** (not implemented; no screenshot is shown) |

## Relationship to `paper-evidence/`

On 7 December 2026 an earlier candidate of this lab (the R5 base) was merged into this repository as `paper-evidence/`
(pull request #1). `paper-research/` is the newer, complete package: the same evidence code plus crash-recovery tests, the
idea-to-map prototype, the full documentation set and the diagrams. Where the two differ, `paper-research/` is current.

## How it works

![Lifecycle: begin transaction, book the close once, write the outbox row, commit; if the evidence database is locked the row stays pending and is delivered once later; reconciliation passes only when every close has evidence](docs/images/evidence_lifecycle.png)

1. A paper close and its evidence intent are written in **one** database transaction.
2. A delivery pass copies the evidence into the evidence database. If that database is locked, the row
   stays `PENDING` with the real error, and a later pass delivers it. Delivery may be attempted more than once (for example after a
   crashed worker's 30 s lease expires), but the evidence write is idempotent, so the result is **exactly one evidence row per close**.
3. `tools/evidence_reconcile.py` reads both databases and exits 0 only when every close has evidence.

More detail: [ARCHITECTURE.md](ARCHITECTURE.md), [PAPER_TRADING.md](PAPER_TRADING.md).

## Run the safe paper demo (offline, about a minute)

Python 3.10–3.14, standard library only, no network, no keys.

```
python -m venv .venv
# Linux/macOS: . .venv/bin/activate      Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt     # installs nothing: standard library only
python quickstart.py --out quickstart_out
python tests/run_all.py
python release_check.py
```

Expected: `QUICKSTART PASS 12 passed, 0 failed`, `RUN_ALL PASS 8/8`, `RELEASE_CHECK PASS`.
Two `database is locked` lines are printed **on purpose**: step 1 holds a lock to prove the close is still
booked once and its evidence is delivered later. Full walkthrough: [QUICKSTART.md](QUICKSTART.md).

![Actual quickstart output from a clean run of this folder: twelve checks, all PASS](docs/images/quickstart_output.png)

## Experimental: from a shared idea to a strategy map (PROTOTYPE, SYNTHETIC)

"Someone shares a trade idea. What would it take to trust it?" The prototype captures the idea with its
publication time, states its entry, invalidation and horizon, freezes the replay inputs with a sha256,
replays it on paper against a matched benchmark after costs, and places it on a day-by-hour map where
sparse cells stay grey. Open `quickstart_out/idea_to_map_SYNTHETIC/idea_to_map.html` after the quickstart.

### What to look for

Grey cells mean too few scored ideas to say anything. A cell earns colour only after three scored ideas, and every number
shown is after costs against a matched benchmark.

<p><img src="docs/images/idea_to_map_prototype_SYNTHETIC.png" alt="Prototype strategy map on synthetic data: a day-by-hour grid where most cells are grey because fewer than three ideas were scored, a selected cell showing two scored outcomes, the evidence gaps, and three synthetic ideas with their results against a benchmark" width="420">
<img src="docs/images/substrate_heatmap_FIXTURE.png" alt="Substrate heatmap prototype rendered from a database labelled FIXTURE" width="420"></p>

Nothing in the prototype places, ranks or triggers a trade. Mention spikes and source records are context
for a human only. Stocks, forex, DeFi and NFT adapters are not built.

## Why execution truth matters

![Price truth: observational marks drive displays only; executable exact-size quotes are the only basis for booking; one measured round trip cost about 7.2 percent before any price move](docs/images/price_truth.png)

A price you can see is not a price you can trade at your size. Earlier versions of this project booked some
profits from observational marks; those numbers did not survive re-pricing against executable quotes.
This release only books against exact-size executable quotes, after a fixed exit haircut and fees.
See [PRICE_TRUTH.md](PRICE_TRUTH.md).

## Why profitability is not claimed

- In the December 2026 host paper runs (237 positions), the median cost of a round trip was about 7% before
  any price move, and the median best move after the first executable quote was about zero.
- Historical "winning" sessions from mid-2026 used observational marks, pre-dated the current accounting,
  or were recorded only in summaries whose source data was not kept. None can be reproduced today.
- No strategy has been tested out of sample under the current accounting.

So the honest claim is about **method** (evidence that cannot be lost, prices that could be traded, tests
that cannot silently pass), not returns. See [STRATEGY_RESEARCH.md](STRATEGY_RESEARCH.md) and
[LIMITATIONS.md](LIMITATIONS.md).

## Reproduce it

![Reproducibility workflow: clean folder, virtual environment, requirements, quickstart, test runner, release check, then confirm the tree is unchanged](docs/images/reproducibility.png)

Every number about this folder comes from the commands above. Verified from a clean copy in a no-network
namespace on Linux x86_64 with Python 3.11, 3.12 and 3.13. Windows and macOS have not been tested.
See [REPRODUCIBILITY.md](REPRODUCIBILITY.md).

## More

[ARCHITECTURE](ARCHITECTURE.md) · [CONFIGURATION](CONFIGURATION.md) · [PROVIDER_ARCHITECTURE](PROVIDER_ARCHITECTURE.md) ·
[SECURITY](SECURITY.md) · [LIMITATIONS](LIMITATIONS.md) · [ROADMAP](ROADMAP.md) · [CONTRIBUTING](CONTRIBUTING.md) ·
[CHANGELOG](CHANGELOG.md) · [RELEASE_NOTES](RELEASE_NOTES.md) · [docs/PARITY.md](docs/PARITY.md) · [docs/PROVENANCE.md](docs/PROVENANCE.md)

## Licence

Apache License 2.0, the same licence as the rest of this repository. See [LICENSE](LICENSE).

Not a product. Not available. Not financial advice.
