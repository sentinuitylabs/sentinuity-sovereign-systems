# Release notes — Sentinuity v2.3.0 — Paper Research Infrastructure, Execution Evidence and Reproducible Simulation (proposed, 7 Dec 2026)

**Prepared for owner review. Nothing has been pushed, tagged or released.**

Title: *Sentinuity v2.3.0 — Paper Research Infrastructure, Execution Evidence and Reproducible Simulation*

## Summary
- One evidence row per paper close (committed with the close, idempotent delivery, crash-tested), a read-only
  reconciliation tool, an offline quickstart, a test runner that
  cannot silently pass and a content gate: implemented and tested here.
- Idea-to-map and Substrate heatmap: prototypes on synthetic or fixture data.
- Engine-side changes (executable entry truth, $5 session cap, restart baseline): implemented on the host,
  not runtime-validated in public.
- No profitability is claimed. See STRATEGY_RESEARCH.md and LIMITATIONS.md.
- Licence: Apache-2.0, as for the rest of the repository.
- Placement: new folder `paper-research/`, beside the earlier `paper-evidence/` merged on 7 Dec (PR #1); rollback is
  `git revert` of the merge commit.
- Corrections to earlier figures (entry age, discovery "errors") are listed in CHANGELOG.md.

---

## Earlier candidate notes (R5 / R5.1)

**Staged for owner review only. No push, tag, release or PR has been made.**

## R5.1 addendum (7 Dec 2026)
Adds one PROTOTYPE on SYNTHETIC data, `prototypes/idea_to_map/`, and quickstart step 6. Nothing in the
R5 public files changed (`services/`, `tools/`, `migrations/`, `release_check.py` are byte-identical).
Verified from a clean directory in a no-network namespace on Python 3.11, 3.12 and 3.13 (Linux x86_64):
quickstart 12/12, run_all 7/7, release check PASS. Windows still untested.

## What changed
A small, standalone, paper-only package that shows what can be proved at the end of a paper run:
every closed paper position gets exactly one evidence record, even when the evidence database is
locked at the moment of the close, and a reconciliation tool says PASS only when that is true.
It ships with an offline quickstart on synthetic data, a test runner that cannot silently pass, and a
content gate that keeps signing/order code, secrets and identifiers out.

## Why
The D57S1A paper run lost close evidence when the evidence DB was busy (closes booked, evidence never
written). R4 moved the evidence into an outbox committed with the close; R5 fixed the core blockers.
The R4 review also found the test runner, release gate and signer scan too weak to trust.

## How it was verified
- The three core files are byte-identical to the host-tested R5+R4 candidate tree
  (tree digest `2ab7f171dbda25706e5e8b887691590c7fd2f17f3a347edb3eb03cf4cf59abcc`); see `docs/PROVENANCE.md`.
- On the host, the full tree passed: core 31/31, R4 outbox 42/42, exit-integrity 25/25, modest replay 10/10
  (6 Dec, scratch copies).
- This package, from a clean directory with a fresh venv inside a no-network namespace (`unshare -rn`):
  quickstart 11/11, `tests/run_all.py` 6/6, `release_check.py` PASS (0 blocking, 6 allow-listed deny-list
  definitions) on Linux x86_64 with Python 3.14.4 (owner's host), 3.10.22 and 3.13.5 (separate build box).
  The first clean run failed (the gate scanned `.venv`); fixed and re-run. The tests leave the tree unchanged.

## Still experimental or missing
- Everything under `prototypes/` (heatmap is FIXTURE data only).
- No clean Windows test (E9), no reproducible installer build, no macOS test.
- Licence: resolved in v2.3.0 (Apache-2.0).
- The $5 cap, restart baseline, tier-2 gate, Gate 4 and the paper session itself are host-only.

## Exact tested content
See `docs/PROVENANCE.md` for per-file sha256 and the matching host files. The staged local commit id
and format-patch / bundle hashes are recorded in the handoff (`STAGING.md`), outside this tree.

## Rollback
Nothing is published, so nothing needs rolling back tonight. The candidate is staged as a standalone
tree because the public base is ambiguous (two public repositories). If the owner merges it into either
repository, place it under a new subdirectory (v2.3.0 uses `paper-research/`): then no existing file changes
(both repositories already have a root `README.md` and `.gitignore`, and `sentinuity-sovereign-systems`
also has `requirements.txt`, `RELEASE_NOTES.md`, `services/__init__.py` and `tools/`). Rollback is then
`git revert <merge commit>` or deleting the review branch. The candidate adds no migration to any
existing database.
