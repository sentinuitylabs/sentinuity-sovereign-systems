#!/usr/bin/env python3
"""
evidence_reconcile.py - EVIDENCE_OUTBOX_R4_20261206. Close-evidence completeness for a run.

    python evidence_reconcile.py --root <ROOT> [--after-id N] [--deliver] [--json out.json]

READ-ONLY by default (both DBs opened mode=ro). For every CLOSED paper position (id > --after-id) it reports:
  DELIVERED          outbox row delivered and the exit_close_evidence row exists
  PENDING            outbox row committed with the close, not yet delivered (recoverable; last error shown)
  DELIVERED_MISSING  outbox says delivered but the evidence row is absent (e.g. price-truth DB restored) -> re-queue
  LEGACY_OK          pre-R4 close (no outbox row) whose evidence row exists
  LEGACY_MISSING     pre-R4 close with no evidence row (the D57S1A failure mode; not recoverable from the DBs)
plus spooled records still waiting in runtime/evidence_spool. --deliver (not read-only) re-queues DELIVERED_MISSING,
replays spools of finished processes and drains the outbox, then reports again.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path


def _ro(path: Path):
    c = sqlite3.connect("file:%s?mode=ro" % path.as_posix(), uri=True, timeout=10)
    c.execute("PRAGMA query_only=ON")
    return c


def evidence_completeness(root, after_id: int = 0) -> dict:
    root = Path(root).resolve()
    m = _ro(root / "sentinuity_matrix.db")
    tp = root / "sentinuity_price_truth.db"
    t = _ro(tp) if tp.exists() else None
    closed = [r[0] for r in m.execute("SELECT id FROM paper_positions WHERE status='CLOSED' AND id > ? ORDER BY id", (int(after_id),))]
    has_outbox = bool(m.execute("SELECT 1 FROM sqlite_master WHERE name='exit_evidence_outbox'").fetchone())
    ob = {}
    if has_outbox:
        for k, st, att, err in m.execute("SELECT outbox_key, status, attempts, last_error FROM exit_evidence_outbox WHERE kind='close'"):
            ob[k] = (st, att, err)
    by_key, by_pos = set(), set()
    if t is not None:
        cols = {r[1] for r in t.execute("PRAGMA table_info(exit_close_evidence)")}
        if "outbox_key" in cols:
            by_key = {r[0] for r in t.execute("SELECT outbox_key FROM exit_close_evidence WHERE outbox_key IS NOT NULL")}
        by_pos = {r[0] for r in t.execute("SELECT DISTINCT position_id FROM exit_close_evidence")}
    rows, counts = [], {}
    for pid in closed:
        key = "close:%d" % pid
        if key in ob:
            st, att, err = ob[key]
            if st == "DELIVERED":
                state = "DELIVERED" if (key in by_key or pid in by_pos) else "DELIVERED_MISSING"
            else:
                state = "PENDING"
        else:
            st, att, err = None, None, None
            state = "LEGACY_OK" if pid in by_pos else "LEGACY_MISSING"
        counts[state] = counts.get(state, 0) + 1
        if state not in ("DELIVERED", "LEGACY_OK"):
            rows.append({"position_id": pid, "state": state, "attempts": att, "last_error": err})
    spool_dir = root / "runtime" / "evidence_spool"
    spooled = 0
    if spool_dir.is_dir():
        for f in spool_dir.glob("evidence.*.jsonl*"):
            if not f.name.endswith(".corrupt"):
                spooled += sum(1 for line in f.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip())
    complete = counts.get("DELIVERED", 0) + counts.get("LEGACY_OK", 0)
    return {"closed": len(closed), "with_evidence": complete,
            "completeness": round(complete / len(closed), 4) if closed else None,
            "counts": counts, "spooled_records": spooled, "outbox_present": has_outbox, "incomplete": rows}


def deliver(root) -> dict:
    root = Path(root).resolve()
    sys.path.insert(0, str(root))
    os.chdir(root)
    from core.schema import get_connection
    from services import evidence_outbox as ob
    from services.price_truth_schema import connect
    rep = evidence_completeness(root)
    requeue = ["close:%d" % r["position_id"] for r in rep["incomplete"] if r["state"] == "DELIVERED_MISSING"]
    if requeue:
        m = get_connection()
        try:
            m.executemany("UPDATE exit_evidence_outbox SET status='PENDING' WHERE outbox_key=?", [(k,) for k in requeue])
        finally:
            m.close()
    return {"requeued": len(requeue), "spool": ob.replay_spool(connect),
            "outbox": ob.deliver_pending(get_connection, connect, limit=100000, ignore_backoff=True)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--after-id", type=int, default=0)
    ap.add_argument("--deliver", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    out = {"before": evidence_completeness(a.root, a.after_id)}
    if a.deliver:
        out["delivery"] = deliver(a.root)
        out["after"] = evidence_completeness(a.root, a.after_id)
    text = json.dumps(out, indent=1, default=str)
    if a.json:
        Path(a.json).write_text(text, encoding="utf-8")
    print(text)
    final = out.get("after", out["before"])
    return 0 if final["closed"] == final["with_evidence"] and not final["spooled_records"] else 1


if __name__ == "__main__":
    sys.exit(main())
