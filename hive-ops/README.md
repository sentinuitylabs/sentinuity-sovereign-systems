# Hive Ops R1.1: local accountability ledger

A local observer on `127.0.0.1:8765`. It uses the standard library only. It has no trading controls, executes no agents and holds no credentials.

- `hive.py serve` serves the board. It accepts the Host header `127.0.0.1:8765` or `localhost:8765` only.
- `hive_feed.py` records **real** state transitions read from evidence files: session start, each segment, session end, and Foundry jobs. Missing evidence produces no event, so the board shows UNINSTRUMENTED.
- Identities and evidence labels are self-reported. A label is not proof of independent verification.

Tests: `python3 -m unittest discover -p "test_hive*.py"`.
