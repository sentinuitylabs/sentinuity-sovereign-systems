"""Append-only research event log (bounded). An event is emitted only when real work happens; the Living Lattice
draws pulses from these events and nothing else."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from . import gate

CHANNELS = {"scouts>foundry", "datasets>gate", "gate>evidence", "evidence>arena", "arena>council", "council>owner",
            "arena>wallets", "wallets>council", "jobs>arena", "market>observation", "observation>telemetry", "telemetry>foundry"}
MAX_BYTES = 5 * 1024 * 1024


def path(state=None) -> Path:
    return Path(state or gate.STATE) / "events.jsonl"


def emit(channel: str, kind: str, detail: str = "", state=None, **extra) -> dict:
    if channel not in CHANNELS: raise ValueError(f"unknown channel {channel}")
    p = path(state); p.parent.mkdir(parents=True, exist_ok=True)
    if p.is_file() and p.stat().st_size > MAX_BYTES:
        os.replace(p, p.with_suffix(".1.jsonl"))
    ev = {"at": time.time(), "channel": channel, "kind": kind, "detail": str(detail)[:200], **extra}
    with open(p, "a") as f: f.write(json.dumps(ev, default=str) + "\n")
    return ev


def recent(state=None, since_s=3600, max_bytes=512 * 1024) -> list:
    p = path(state)
    if not p.is_file(): return []
    with open(p, "rb") as f:
        f.seek(0, 2); n = f.tell(); f.seek(max(0, n - max_bytes)); raw = f.read().decode("utf-8", "replace")
    cut = time.time() - since_s; out = []
    for l in raw.splitlines():
        try: e = json.loads(l)
        except ValueError: continue
        if e.get("at", 0) >= cut: out.append(e)
    return out
