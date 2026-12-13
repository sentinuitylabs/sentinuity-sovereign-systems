"""Smart Money Observatory: wallet quality with explicit uncertainty, copyability and a co-trading relationship graph,
computed only from gate-approved trade records in the private store. Descriptive and ex post: these statistics are
NOT point-in-time features (the arena's WalletBook is the point-in-time version).

Quality per wallet: closed round trips (n), mean and median realised return, share positive, bootstrap CI of the mean,
worst round trip, max drawdown over the sequence of round trips, activity span. Copyability: reserve-implied price
change between a wallet's buy and a follower acting 2 s and 5 s later (positive = the follower pays more).
Graph: wallets buying the same mint within 10 s of each other on >= 3 distinct mints; edge confidence = shared / min(mints).
Funding relationships: BLOCKED (needs SOL transfer history; not in trade records).
"""
from __future__ import annotations

import bisect
import json
import math
from collections import defaultdict
from pathlib import Path

from . import arena, stats


def analyse(bucket_files, *, min_closes=5, co_window_s=10.0, min_shared=3, max_graph_nodes=400):
    closes = defaultdict(list); buys_by_mint = defaultdict(list); follow = defaultdict(lambda: [[], []]); mints_of = defaultdict(set)
    for f in bucket_files:
        d, bm = arena._load_bucket(f)
        for t, w, r in arena.wallet_closes(d, bm): closes[w].append((t, r))
        for mint, ii in bm.items():
            landed = [i for i in ii if not d["failed"][i]]
            times = [float(d["event_time"][i]) for i in landed]
            px = []
            for i in landed:
                vs, vt = d.get("v_sol_reserves", [None])[i], d.get("v_token_reserves", [None])[i]
                px.append(float(vs) / float(vt) if vs and vt else None)
            for k, i in enumerate(landed):
                if not arena._side_is_buy(d["side"][i]) or px[k] is None: continue
                w = d["wallet"][i]; buys_by_mint[mint].append((times[k], w)); mints_of[w].add(mint)
                for slot, lag in ((0, 2.0), (1, 5.0)):
                    j = bisect.bisect_left(times, times[k] + lag)
                    if j < len(times) and px[j]: follow[w][slot].append(px[j] / px[k] - 1)
    quality = []
    for w, xs in closes.items():
        if len(xs) < min_closes: continue
        xs.sort(); rets = [r for _, r in xs]
        quality.append({"wallet": w, "n_round_trips": len(rets), "mean_return": stats.mean(rets), "median_return": sorted(rets)[len(rets) // 2],
                        "share_positive": sum(1 for r in rets if r > 0) / len(rets), "ci95_mean": stats.bootstrap_ci(rets, n=500, seed=3),
                        "worst": min(rets), "max_drawdown_returns": stats.max_drawdown(rets), "span_s": xs[-1][0] - xs[0][0],
                        "copy_slippage_2s": stats.mean(follow[w][0]) if follow[w][0] else None,
                        "copy_slippage_5s": stats.mean(follow[w][1]) if follow[w][1] else None,
                        "uncertainty": "high" if len(rets) < 20 else ("medium" if len(rets) < 50 else "lower"),
                        "survivorship_note": "ranked on realised round trips only; wallets that never closed are absent"})
    quality.sort(key=lambda q: (q["ci95_mean"] or [-9])[0], reverse=True)
    keep = {q["wallet"] for q in quality[:max_graph_nodes]}
    pair = defaultdict(set)
    for mint, bs in buys_by_mint.items():
        bs = [b for b in sorted(bs) if b[1] in keep]
        for a in range(len(bs)):
            for b in range(a + 1, len(bs)):
                if bs[b][0] - bs[a][0] > co_window_s: break
                if bs[a][1] != bs[b][1]: pair[tuple(sorted((bs[a][1], bs[b][1])))].add(mint)
    edges = [{"a": a, "b": b, "shared_mints": len(m), "confidence": round(len(m) / max(1, min(len(mints_of[a]), len(mints_of[b]))), 3)}
             for (a, b), m in pair.items() if len(m) >= min_shared]
    edges.sort(key=lambda e: -e["shared_mints"])
    return {"wallets_with_closes": len(closes), "qualified_wallets": len(quality), "quality_top": quality[:200], "edges": edges[:2000],
            "funding_relationships": {"status": "BLOCKED", "why": "needs SOL transfer / funding-source history (e.g. Helius) - not in trade records"},
            "method": __doc__.strip().splitlines()[0]}


def write_private(result, out_dir):
    p = Path(out_dir); p.mkdir(parents=True, exist_ok=True)
    (p / "wallet_evidence.json").write_text(json.dumps(result, indent=1, default=str))
    return p / "wallet_evidence.json"


def _median(xs):
    xs = sorted(xs); return xs[len(xs) // 2] if xs else None


def public_aggregate(result) -> dict:
    """Aggregates only (no addresses): safe for a public release subject to the dataset's publish_aggregates gate."""
    q = result["quality_top"]
    return {"qualified_wallets": result["qualified_wallets"], "median_round_trips": (sorted(x["n_round_trips"] for x in q)[len(q) // 2] if q else None),
            "share_with_ci_lower_above_zero": (sum(1 for x in q if x["ci95_mean"] and x["ci95_mean"][0] > 0) / len(q)) if q else None,
            "median_copy_slippage_5s": _median([x["copy_slippage_5s"] for x in q if x["copy_slippage_5s"] is not None]),
            "edges": len(result["edges"])}
