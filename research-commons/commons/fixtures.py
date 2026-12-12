"""Deterministic synthetic market fixtures (dataset 'synthetic-v1').

The data is generated from a fixed seed and committed as CSV with a SHA-256 manifest. Replays check
the manifest before reading, so a tampered or partial fixture fails closed. The series include
deliberate stale quotes, missing bars and thin-liquidity stretches so rule sets can be tested
against bad data. It is not real market data and says nothing about any real asset.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic-v1"
MARKETS = ["SYN-A", "SYN-B", "SYN-C", "SYN-D", "SYN-E", "SYN-F"]
BARS = 1500
SEED = 20261212
COLS = ["bar", "price", "volume", "liquidity_usd", "quote_age_s"]


class FixtureError(RuntimeError):
    pass


def _series(name: str, rng: random.Random):
    drift = rng.uniform(-0.0004, 0.0004); vol = rng.uniform(0.006, 0.03)
    price = rng.uniform(0.5, 50.0); liq = rng.uniform(20_000, 400_000)
    regime = 0; rows = []
    for b in range(BARS):
        if rng.random() < 0.01: regime = rng.choice([-1, 0, 0, 1])          # occasional trend regimes
        shock = rng.gauss(drift + regime * vol * 0.25, vol)
        if rng.random() < 0.004: shock += rng.choice([-1, 1]) * vol * rng.uniform(4, 9)   # jumps
        price = max(1e-6, price * math.exp(shock))
        liq = max(500.0, liq * math.exp(rng.gauss(0, 0.02)))
        volume = max(0.0, rng.lognormvariate(math.log(liq * 0.05), 0.6) * (1 + 3 * abs(shock) / vol))
        age = rng.choice([1, 1, 2, 2, 3, 4, 5]) if rng.random() > 0.06 else rng.choice([15, 30, 45, 90, 240])
        row = [b, f"{price:.8f}", f"{volume:.2f}", f"{liq:.2f}", str(age)]
        if rng.random() < 0.012:                                              # missing observations
            row[1] = ""; row[4] = ""
        rows.append(row)
    return rows


def generate(root: Path = ROOT) -> dict:
    """Write the fixture CSVs and MANIFEST.json. Running it again reproduces identical bytes."""
    root.mkdir(parents=True, exist_ok=True)
    manifest = {"dataset": "synthetic-v1", "seed": SEED, "bars": BARS, "markets": {}, "note": "synthetic data only"}
    for i, m in enumerate(MARKETS):
        rng = random.Random(SEED * 100 + i)
        buf = io.StringIO(); w = csv.writer(buf, lineterminator="\n"); w.writerow(COLS); w.writerows(_series(m, rng))
        data = buf.getvalue().encode()
        (root / f"{m}.csv").write_bytes(data)
        manifest["markets"][m] = hashlib.sha256(data).hexdigest()
    (root / "MANIFEST.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return manifest


def load(root: Path = ROOT) -> tuple[dict, str]:
    """Return {market: [row dicts]} and the manifest digest, after verifying every file hash."""
    mp = root / "MANIFEST.json"
    if not mp.is_file():
        raise FixtureError(f"fixture manifest missing: {mp}")
    raw = mp.read_bytes(); man = json.loads(raw)
    out = {}
    for m in MARKETS:
        f = root / f"{m}.csv"
        if not f.is_file():
            raise FixtureError(f"fixture file missing: {f.name}")
        data = f.read_bytes()
        if hashlib.sha256(data).hexdigest() != man["markets"].get(m):
            raise FixtureError(f"fixture {f.name} does not match its manifest hash (tampered or partial)")
        rows = []
        for r in csv.DictReader(io.StringIO(data.decode())):
            rows.append({"bar": int(r["bar"]),
                         "price": float(r["price"]) if r["price"] else None,
                         "volume": float(r["volume"]),
                         "liquidity_usd": float(r["liquidity_usd"]),
                         "quote_age_s": float(r["quote_age_s"]) if r["quote_age_s"] else None})
        out[m] = rows
    return out, hashlib.sha256(raw).hexdigest()
