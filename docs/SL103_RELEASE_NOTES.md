# SL103 — Connected Architecture & Genesis Developer Preview

13 December 2026 · Experimental research source, not a trading service.

## What this update adds relative to SL100
- Research Foundry R3: dataset permission checks, run-bound reconciliation evidence, research arena and Living Lattice status/navigation; no dataset distributed.
- Hive Ops R1.1: local accountability interface and evidence-derived session transition feed. Missing evidence is not fabricated.
- Genesis: interactive development prototype and shared state, discovery, configuration and platform adapter code. Installation steps in the prototype are simulated. No cross-platform installer is available.
- Historical framework: explicit opt-ins for listed paid AI providers and separate paid fallback opt-in; regression tests for those routes and public execution safeguards. This does not promise zero provider cost or turn the historical framework into supported software.
- Source provenance and manifest integrity, plus third-party licence inventory.

## Scope and limitations
The maintainer's Ubuntu installation reported SL103 verification PASS and Terminal R1 deployment with 45 passing tests. These local results do not establish clean-machine compatibility or unattended operation. Private launcher/dashboard patches, Terminal R1, credentials, datasets and runtime evidence are not part of this release. The Terminal demonstrated locally uses synthetic data. The supported offline research labs from SL100 remain available; the newly added components are experimental. No real-money trading, financial advice, signals or performance claims. Older historical tags may lack current safeguards. See LEGACY_SCOPE.md.

## Getting started
- Genesis: open `genesis/Sentinuity_Genesis_Preview.html` locally; this prototype installs nothing.
- Research Foundry: read `research-foundry/README.md`; do not install into an existing runtime without review.
- Hive Ops: read `hive-ops/README.md`; live evidence integration depends on external runtime evidence.
- Existing offline research: see the main README.

Tests are source-level checks, not a safety certification. Licences: Apache-2.0 for the included new components; staging requires explicit maintainer confirmation of distribution rights. Third-party notices and trademarks remain separate.
