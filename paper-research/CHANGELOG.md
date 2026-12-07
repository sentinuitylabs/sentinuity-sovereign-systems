# Changelog

## [2.3.0-paper-research] — proposed, 2026-12-07 (prepared for owner review; not published)

Release title: *Sentinuity v2.3.0 — Paper Research Infrastructure, Execution Evidence and Reproducible Simulation*

Added as a new folder `paper-research/` in `sentinuity-sovereign-systems`. No existing repository file changes.

### Added
- Release documentation: README (feature status table), ARCHITECTURE, QUICKSTART, CONFIGURATION,
  PAPER_TRADING, PRICE_TRUTH, PROVIDER_ARCHITECTURE, STRATEGY_RESEARCH, REPRODUCIBILITY, SECURITY,
  LIMITATIONS, ROADMAP, CONTRIBUTING.
- `docs/images/`: code-derived diagrams (architecture, evidence lifecycle, price truth, provider fallback,
  risk governance, reproducibility) and real screenshots of this folder's own outputs (quickstart, idea-to-map
  on SYNTHETIC data, heatmap on FIXTURE data). Metadata stripped. No dashboard screenshots: not shipped.
- `examples/paper_config.example.json` (placeholders only).
- `LICENSE`: Apache-2.0, identical to the repository's existing licence (replaces `LICENSE_PENDING.md`).

### Added (final pass)
- `tests/test_outbox_crash_recovery.py`: 9 crash-recovery checks (processes killed before commit, after the evidence
  write and after claiming; two concurrent deliverers; a lost delivered mark). Wired into `tests/run_all.py` (now 8/8).
- README section on the relationship to `paper-evidence/` (merged 7 Dec as PR #1).

### Corrected (final pass)
- "Exactly-once delivery" wording replaced by the precise claim: at-least-once delivery with an idempotent write, so
  each close ends with exactly one evidence row.
- Entry-age figure: the earlier "median signal age 65 s" mixed two clocks; replaced by measured stage ages.
- Discovery: the earlier "public RPC errors on about half its responses" misread a counter of failed on-chain
  transactions; replaced by the measured coverage problem (full 100-signature page on every poll).

### Changed
- `release_check.py`: the extensionless `LICENSE` file is now scanned as text. Before this, the gate
  (correctly) blocked it as an unreviewed file, which is how the change was found.
- `prototypes/public_setup_register/test_schema.py`: a personal first name used as a fixture reviewer id is
  now `reviewer_1` (data minimisation; the test result is unchanged).

### Unchanged
- All other code (`services/`, `tools/`, `migrations/`, `prototypes/`, `quickstart.py`, `tests/`) is
  byte-identical to the R5.1 candidate (commit dbf960c5).

## [R5.1-public-candidate] — 2026-12-07 (staged for review, not published; base: R5 candidate commit 45f4c28)

### Added
- `prototypes/idea_to_map/` (PROTOTYPE, SYNTHETIC): one shared trade idea followed end to end. Register
  extension `register_calls.sql` (stated entry, invalidation, horizon, version, edits, ambiguity and
  disclosed-interest flags, eligibility with reason, mentions, immutable replay inputs and results);
  `idea_to_map.py` (capture, normalise, unique-source mention velocity vs baseline with repost and
  overlapping-account dedup, frozen inputs + sha256, paper replay vs matched benchmark after costs with
  intent-to-treat scoring, source record with sample size, coverage and bootstrap interval, day-by-hour map
  with time-zone and regime switch and drill-down); `test_idea_to_map.py` (23 checks).
- Quickstart step 6 and a `run_all` entry for the prototype tests: quickstart 12 checks, run_all 7.

### Fixed during this build
- First replay draft compared only filled limit-entry ideas with a market-entry benchmark, which flatters
  ideas (survivorship). No-fills now score 0% against the benchmark; stops that gap through fill at the gap.


## [R5-public-candidate] — 2026-12-07 (staged for review, not published)

### Added
- `services/evidence_outbox.py` (EVIDENCE_OUTBOX_R4_20261206): a paper close and its evidence outbox row
  commit in one transaction; delivery to the evidence DB is retried with back-off, leased, and idempotent.
- `services/exit_quote_gate.py`: evidence tables plus idempotent close-evidence writes keyed by `outbox_key`.
- `tools/evidence_reconcile.py`: read-only completeness report per run; exit 1 when any close lacks evidence.
- `migrations/0001_synthetic_paper_ledger.sql`: minimal paper ledger for the offline demo.
- `quickstart.py`: offline, synthetic, 11 pass/fail checks (exactly-once evidence, duplicate protection,
  separate incomplete-session test, FIXTURE heatmap, compatibility scan).
- `tests/run_all.py`: single runner that exits non-zero on any failure and self-tests that behaviour.
- `release_check.py` + `RELEASE_ALLOWLIST.json`: content gate (forbidden files, signer/order code,
  secrets and identifiers) with a planted-file negative control; also runs the installer's own signer scan.
- Prototypes: compatibility scan (R5), installer preflight module (R3 + R5 payload binding), Substrate
  heatmap (FIXTURE), public setup register schema.
- `docs/PARITY.md`, `docs/PROVENANCE.md`, `LICENSE_PENDING.md`.

### Fixed (relative to findings in the R4 review)
- The test runner could exit 0 when a suite failed → `tests/run_all.py` fails on any child failure and proves it.
- The release gate checked the version only → `release_check.py` inspects content.
- The signer scan matched a short fixed list → broader signer/order and secret/identifier patterns;
  hits must be allow-listed with a reason.
- Found during tonight's clean-directory test: `release_check.py` scanned the user's `.venv`, so the
  documented quickstart failed its own gate. Virtualenvs are now skipped; the re-run passed.
- Found tonight: the R5 `test_compat_scan.py` rewrites its own fixture files from the machine it runs on
  (host paths, ports, versions). `tests/run_all.py` now runs it on a temporary copy; the shipped fixtures are
  the R5 originals, and the tree is verified unchanged after the tests.

### Not included (host-only, see docs/PARITY.md)
- Execution engine (R5+R4 combined, tier-2 gate), fixed paper launcher ($5 cap, restart baseline), Gate 4,
  dashboards, Hive/World views, Strategy Lab, full installer.
