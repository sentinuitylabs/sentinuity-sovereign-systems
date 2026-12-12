# SL100: what exists, what is public, what is not

**Snapshot: 12 December 2026.** The maintainer's internal runtime and this public repository are different things. This page keeps them apart.

## Published in this repository (runnable, tested)

| Component | Status | Evidence you can check |
|---|---|---|
| `research-commons/` rule-set kit | New in SL100. Runnable offline on synthetic data | `python3 -m commons quickstart`; `python3 tests/run_all.py` (28 tests); CI job `research-commons` |
| `paper-research/` evidence integrity | From v2.3.0, unchanged | `python3 quickstart.py` (12 checks); `python3 tests/run_all.py`; CI job `paper-labs` |
| `paper-evidence/` evidence lab | From v2.2.x, unchanged | `python3 quickstart.py` (11 checks); `python3 tests/run_all.py`; CI job `paper-labs` |
| Live-submission stub in the historical framework | Present since 2 Oct 2026 | `python3 tools/public_boundary_check.py`; CI job `boundary` |

## Internal only (maintainer's machine, not published)

| Area | Internal state on 12 Dec 2026 | Why it is not public |
|---|---|---|
| Guided desktop launcher (mode, markets, modules, duration, readiness, launch) | Working on the maintainer's Ubuntu laptop, recorded 13:44 AEDT | Depends on owner-signed policies, keys and a private reviewed engine; no clean-machine install test |
| Installation verifier | 60 pass, 3 warnings, 0 fail at 13:19 AEDT. The three warnings: the paper budget had not yet been opened by the owner, and two optional local monitoring services were not answering | An installation check on one machine. It is not a trading qualification, a security audit or a test of this repository |
| Continuous Solana market observation | Ran 13:45–14:23 AEDT and continuing, with zero positions and no simulated entries | Uses the private runtime |
| Discovery, liquidity analysis and executable-quote monitoring | Ready for observation | A quote is not a fill. Provider terms apply |
| Simulated (paper) execution | A one-time qualification run is still outstanding | Not qualified, so not offered |
| Read-only monitoring agents | Observation roles only. No agent can sign, trade or change budgets | Private infrastructure |
| Wallet intelligence | Not implemented | — |
| Substrate tracking and execution | Adapter configuration required / not implemented | — |
| Equities (US, ASX) research | Not available | — |
| Strategy Foundry, Market Dynamics, Replay and Evidence, cross-market comparison | Not available | — |

## What has not been established

No strategy in this project has shown a reliable edge. No profitability, win rate or benchmark-beating claim is made. Earlier internal research results were mixed. The examples in `research-commons/` all lose money after costs on synthetic data, by design and in plain view.
