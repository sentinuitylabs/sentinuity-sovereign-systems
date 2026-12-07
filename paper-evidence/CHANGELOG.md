# Changelog

## Repository update review — 2026-12-07

- Added the public-baseline comparison, optional assistant walkthrough, and the labelled Substrate fixture and SL brand mark.
- Updated the runtime notes to reflect the early R5 stop and the distinction between the lab, the owner-host runtime and the R5.1 reel.
- The lab implementation is the supplied R5 candidate.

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
- `docs/PARITY.md`, `docs/PROVENANCE.md`, `LICENCE.md`.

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
