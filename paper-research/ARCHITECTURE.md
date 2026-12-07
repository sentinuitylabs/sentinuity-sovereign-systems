# Architecture

![Architecture of this release and the private host engine it was extracted from](docs/images/architecture.png)

## In this folder (public, offline)

| Component | File | Role |
| --- | --- | --- |
| Evidence outbox | `services/evidence_outbox.py` | `enqueue_close_in_txn()` writes the evidence intent inside the caller's close transaction; `deliver_pending()` copies it to the evidence DB with leases, retries, back-off and `INSERT OR IGNORE` on `outbox_key` |
| Evidence tables | `services/exit_quote_gate.py` | Creates the evidence tables and performs idempotent close-evidence writes. It also contains exit quote-gating helpers copied as-is from the host tree; they are pure functions over quote records and make no network calls |
| Reconciliation | `tools/evidence_reconcile.py` | Read-only. Joins closes in the paper ledger with evidence rows; prints completeness; exit 1 on any missing or pending close |
| Demo ledger | `migrations/0001_synthetic_paper_ledger.sql` | Minimal synthetic paper ledger for the quickstart |
| Quickstart | `quickstart.py` | Creates synthetic databases in a temporary output folder and runs 12 pass/fail checks |
| Test runner | `tests/run_all.py` | Runs every suite; exits non-zero if any child fails, and proves that it does |
| Content gate | `release_check.py` | Blocks forbidden file names, signer/order code and secret/identifier patterns unless allow-listed with a reason |
| Prototypes | `prototypes/` | Clearly labelled PROTOTYPE code on SYNTHETIC or FIXTURE data |

## On the owner's host (private, described only)

The paper execution engine, discovery and resolution services, paper launcher, loss guards, dashboards and
Hive/World views are **not** in this release. Their close path calls the same `enqueue_close_in_txn()`
contract shipped here; that is the only shared code.

## Signal to execution (host engine, paper mode)

```
discovery (pump monitor, RPC)  ->  qualification (market intelligence, confidence floor)
  ->  admission (executable entry truth: exact-size buy quote required, gap gate)
  ->  paper position (basis = executable buy quote)
  ->  exits (hard stop on executable basis, modest-winner protect, runner lock, max hold)
  ->  close booked on an executable sell quote x (1 - exit haircut) - fees
  ->  evidence outbox row in the same transaction  ->  delivery  ->  reconciliation
```

There is no live path in this folder: no signer, no wallet, no transaction builder. `release_check.py`
fails the build if such code appears.
