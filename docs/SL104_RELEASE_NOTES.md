# SL104 — Unified Research Ecosystem | Developer Preview

13 December 2026. Research software; no live trading or financial recommendations.

## New for public users
- Runnable offline Gold Path lifecycle model in `genesis/genesis_core/ecosystem_preview.py`: Full, Research and Custom modes; component availability filtering; observation-only, zero-spend planning; virtual time for 30 minutes through 24 hours; first scout schedule at minute 5, then every 30 minutes; pressure yielding, degraded outcomes and early stop; deterministic JSON report and SHA-256 manifest.
- Eight regression tests cover planning, permissions, availability, scheduling, failure, stop, tampering and export. The existing Genesis CI test discovery runs them.
- Two actual FIX1 resource-handling corrections in public Research Foundry ingestion and a test. The private legacy reconciliation adapter and private installer are intentionally not distributed.
- New architecture/usage notes and a public/private capability table. Existing SL100 and SL103 functionality remains.

## What changed locally on the maintainer's Ubuntu HP
SL104 FIX1 integrates the existing desktop launcher, selected interfaces, Solana observation, Foundry scheduling, a separate session supervisor and consolidated AI handover. Six- and twelve-hour duration options were added. The installer uses the locked Foundry virtual environment; Python 3.14 path compatibility and recovery-evidence locality were corrected. Installation reported 17 app and 102 Foundry tests passing on Python 3.14.4 with PyArrow 26.0.1. The installed hashes, unchanged launcher pins, four local interfaces and historical reconciliation were verified; historical losses were preserved. Last supplied verification was PARTIAL (exit 3), with a new attended diagnostic outstanding. This is not evidence of profitable simulation or unattended reliability.

| Capability | SL103 public | SL104 public update | Private HP build |
|---|---|---|---|
| Genesis | Interactive installer prototype | Adds executable offline lifecycle model | Desktop Gold Path |
| Research scouts | Experimental Foundry code | Virtual schedule and yield model; Foundry retained | Session-scoped scheduler |
| Supervision/report | Separate interfaces | Deterministic preview events and hash manifest | Separate supervisor and AI handover ZIP design |
| Market data | Offline synthetic labs | No new live market connection | Observation only pending diagnostic |
| Reconciliation | Public evidence contract | Unchanged safety authority | Legacy evidence accepted with losses preserved |
| Execution | No real-money execution | No new execution capability | Paper qualification and permissions outstanding; live prohibited |

## Try it
From `genesis/` with Python 3.10+:

```sh
python3 -B -m genesis_core.ecosystem_preview --out /tmp/sl104-preview --minutes 60 --yield-at 5
python3 -B -m unittest discover -s tests
```

Choose a new output directory. All states, virtual minutes and events are synthetic. No services, scouts, market feeds or agents are started; no credentials or network access are needed. This new preview is a public reimplementation of the planning concepts, not the private controller source. The report is not an installation receipt or safety qualification. Existing Foundry functionality has its own setup and limitations.

## Exclusions and known limits
The private launcher/controller, installation scripts, engine, owner signatures, campaign records, real recovery fixtures, telemetry, captured recordings and Terminal R1 are excluded. OpenClaw gateway reachability does not demonstrate agent work; X is unconfigured and GrokBot bridge absent on the HP. Do not infer cross-platform support or operational readiness. No dataset or new third-party asset is distributed. New source is under the repository's Apache License 2.0 subject to maintainer distribution approval. No additional dependencies for the preview.
