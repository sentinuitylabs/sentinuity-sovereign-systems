# Reproducibility

![Reproducibility workflow](docs/images/reproducibility.png)

## Reproduce this folder's results

```
cp -r paper-research /tmp/sentinuity-check && cd /tmp/sentinuity-check
python -m venv .venv && . .venv/bin/activate
python -m pip install -r requirements.txt
python quickstart.py --out quickstart_out
python tests/run_all.py
python release_check.py
```

To prove there is no network dependency on Linux, prefix each command with `unshare -rn`.

## Recorded results (7 December 2026, Linux x86_64, clean copy, no network)

| Python | quickstart | run_all | release_check |
| --- | --- | --- | --- |
| 3.11 | 12/12 PASS | 8/8 PASS | PASS |
| 3.12 | 12/12 PASS | 8/8 PASS | PASS |
| 3.13 | 12/12 PASS | 8/8 PASS | PASS |

The tests leave the folder unchanged (verified by hashing every file before and after).
Windows and macOS: not yet tested.

## Provenance

`docs/PROVENANCE.md` lists the sha256 of each core file and the host tree it was copied from.
The prototype's replay inputs are frozen with a sha256 stored next to each result.

## What cannot be reproduced from here

Host paper-run measurements (PRICE_TRUTH.md, STRATEGY_RESEARCH.md) depend on private host data. They are
reported for context only.
