# Quickstart

Offline. Synthetic data. Paper only. Python 3.10–3.14, standard library only.

```
python -m venv .venv
# Linux/macOS: . .venv/bin/activate      Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python quickstart.py --out quickstart_out
python tests/run_all.py
python release_check.py
```

Expected final lines: `QUICKSTART PASS 12 passed, 0 failed`, `RUN_ALL PASS 8/8`, `RELEASE_CHECK PASS`.

## What each step proves (synthetic close #201, token FIX201)

1. With the evidence database locked by another connection, the close is still booked once (one SELL row),
   the evidence row is `PENDING` with the real error, and after the lock clears it is delivered (once);
   five further passes deliver nothing. Reconciliation reports completeness 1.0 and exits 0.
2. A duplicate enqueue and a duplicate evidence write still leave exactly one row each.
3. Separate test: an incomplete session (one delivered, one legacy close without evidence, one pending)
   must be reported `NOT reconciled` (exit 1).
4. The Substrate heatmap renders from a database visibly labelled **FIXTURE**.
5. The compatibility scan classifies recorded machine profiles (a supported Windows profile; Python 3.9 refused).
6. The idea-to-map prototype runs end to end on SYNTHETIC data and writes
   `quickstart_out/idea_to_map_SYNTHETIC/idea_to_map.html` (opens offline in any browser).

   ![Sample shared idea captured by the prototype on synthetic data, with its publication and capture times](docs/images/idea_to_map_sample_setup_SYNTHETIC.png)

The two `database is locked` lines printed during step 1 are expected.

## Crash recovery

`tests/run_all.py` also runs `tests/test_outbox_crash_recovery.py`: real child processes are killed before the close commits,
after the evidence write and after claiming a row, and two processes deliver at once. Each close still ends with exactly
one evidence row. Lease expiry is simulated (the 30 s lease is not slept through).

## Windows

`zoneinfo` needs the IANA time-zone database. If step 4 or 6 fails with `ZoneInfoNotFoundError`, run
`python -m pip install tzdata`. A clean Windows run has not been recorded yet.

## Clean-up

Delete `quickstart_out/` and `.venv/`. Nothing is written anywhere else.
