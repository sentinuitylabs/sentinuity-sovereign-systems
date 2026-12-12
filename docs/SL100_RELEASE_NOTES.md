# SL100 research preview: release notes

**Tag:** `sl100-research-preview.1` · **Date:** 12 December 2026 · **Type:** pre-release

## What's new

- **`research-commons/`**: an offline kit for collaborative rule-set research.
  - Rule sets are declarative JSON, validated fail-closed (unknown keys, features, operators and out-of-range values are rejected).
  - Deterministic paper replay on six synthetic markets with stale quotes, gaps, jumps and thin liquidity. Next-bar fills, fees, slippage, a development/evaluation split and a random-entry baseline.
  - Every replay runs inside a network guard. Fixtures are hash-checked. Results carry a digest, and `verify` re-runs the replay to prove a published result reproduces.
  - Three worked examples. All three lose money after costs, and the README explains why that is useful.
  - 28 standard-library tests covering validation, fail-closed data handling, network isolation, determinism and tamper detection.
- **Contribution pathway**: rule-set proposal issue template, pull-request checklist, findings template, code of conduct and private security reporting.
- **CI**: on every push and pull request, runs the Research Commons tests and re-verifies every committed result on Python 3.10–3.13, runs both paper labs and checks that the live-submission stub in the historical framework is intact.
- **Documentation**:
  - new README, SL100 status register, setup guide, research boundaries and architecture;
  - historical framework labelled as unsupported ([LEGACY_SCOPE.md](../LEGACY_SCOPE.md));
  - new on-brand release images.

## Unchanged

`paper-research/`, `paper-evidence/` and all historical framework code. The only exceptions are the two notice banners added to `docs/SETUP.md` and `launch/README_FIRST.txt`.

## Not included

The maintainer's internal SL100 runtime (launcher, observation engine, signed-policy gates). See [SL100_STATUS.md](SL100_STATUS.md).

## Download

The release asset `sentinuity-sl100-research-preview.1.zip` contains only the supported preview (research-commons, paper-research, paper-evidence, the SL100 documents and the licence). A `SHA256SUMS.txt` file is published next to it. It does not contain the historical framework. GitHub's automatic "Source code" archives contain the whole repository, including the historical framework.
