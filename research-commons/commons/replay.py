"""Deterministic paper replay of a rule set against the synthetic fixtures.

Rules of the simulation (documented in docs/RULESET_RESEARCH.md):
- Signals are evaluated on a bar's close; the simulated entry fills at the NEXT bar's price plus
  slippage (no look-ahead). If the next bar is missing, the entry is cancelled.
- A feature that cannot be computed (warm-up, gap, missing quote) makes its condition false:
  missing data never produces a trade (fail closed). Every abstention is counted by reason.
- Exits: take-profit / stop-loss checked on each later bar close with a valid price, minus slippage;
  time exit after max_hold_bars; positions still open at the end close at the last valid price.
- Fees are charged on entry and exit notional. One simulated position per market.
- Everything runs inside commons.guard.no_network(). Nothing here can place, sign or submit an order.
"""
from __future__ import annotations

import hashlib
import json
import math
import random

from . import fixtures, schema
from .guard import no_network

ENGINE = "research-commons/1.0.0"
SPLIT_BAR = 1000            # bars < 1000 = development sample, >= 1000 = evaluation sample
DISCLAIMER = ("Synthetic-data paper simulation for software research. Hypothetical results; not real "
              "markets, not a recommendation, not evidence of future or real-world performance.")


def _mean(xs): return math.fsum(xs) / len(xs)
def _pstdev(xs):
    mu = _mean(xs); return math.sqrt(math.fsum((x - mu) ** 2 for x in xs) / len(xs))
def _median(xs):
    s = sorted(xs); n = len(s); return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
def _sample(rng, population, k):
    """Fisher-Yates using only rng.random(), which Python guarantees is stable across versions."""
    pool = list(population)
    for i in range(min(k, len(pool))):
        j = i + int(rng.random() * (len(pool) - i)); pool[i], pool[j] = pool[j], pool[i]
    return pool[:k]


def _features(rows, i):
    """Features at bar i, or None if any input in the 21-bar window is missing (fail closed)."""
    if i < 21:
        return None, "warmup"
    win = rows[i - 20:i + 1]
    if any(r["price"] is None or r["quote_age_s"] is None for r in win):
        return None, "missing_data"
    p = [r["price"] for r in win]
    rets = [p[k] / p[k - 1] - 1 for k in range(1, len(p))]
    vols = [r["volume"] for r in rows[i - 20:i]]
    mu = _mean(vols); sd = _pstdev(vols) or 1.0
    return {"price": p[-1], "ret_1": rets[-1], "momentum_5": p[-1] / p[-6] - 1, "momentum_20": p[-1] / p[0] - 1,
            "volatility_20": _pstdev(rets), "volume_z_20": (rows[i]["volume"] - mu) / sd,
            "liquidity_usd": rows[i]["liquidity_usd"], "quote_age_s": rows[i]["quote_age_s"]}, None


_CMP = {">": lambda a, b: a > b, ">=": lambda a, b: a >= b, "<": lambda a, b: a < b,
        "<=": lambda a, b: a <= b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b}


def _eval(cond, f):
    if "all" in cond: return all(_eval(c, f) for c in cond["all"])
    if "any" in cond: return any(_eval(c, f) for c in cond["any"])
    return _CMP[cond["op"]](f[cond["feature"]], cond["value"])


def _simulate_market(rows, rs, entries=None):
    """Run one market. If `entries` is given (baseline), enter at those signal bars instead of the rule."""
    ex, co = rs["exit"], rs["costs"]; slip = co["slippage_bps"] / 1e4; fee = co["fee_bps"] / 1e4
    units = rs["sizing"]["paper_units_per_trade"]
    trades, absent = [], {}
    def ab(k): absent[k] = absent.get(k, 0) + 1
    i, n = 0, len(rows)
    while i < n - 1:
        if entries is None:
            f, why = _features(rows, i)
            if f is None:
                ab(why); i += 1; continue
            if not _eval(rs["entry"], f):
                i += 1; continue
        elif i not in entries:
            i += 1; continue
        nxt = rows[i + 1]
        if nxt["price"] is None:
            ab("no_fill_next_bar_missing"); i += 1; continue
        entry_bar, entry_px = i + 1, nxt["price"] * (1 + slip)
        last_px, exit_bar, reason, unmarked = None, None, None, 0
        j = entry_bar + 1
        while j < n:
            px = rows[j]["price"]
            if px is None:
                unmarked += 1
            else:
                last_px = px; r = px * (1 - slip) / entry_px - 1
                if r * 100 >= ex["take_profit_pct"]: exit_bar, reason = j, "take_profit"; break
                if r * 100 <= -ex["stop_loss_pct"]: exit_bar, reason = j, "stop_loss"; break
                if j - entry_bar >= ex["max_hold_bars"]: exit_bar, reason = j, "time"; break
            j += 1
        if exit_bar is None:
            if last_px is None:
                ab("no_exit_price_available"); i = n; break
            exit_bar, reason = j - 1, "end_of_data"
            while rows[exit_bar]["price"] is None: exit_bar -= 1
        exit_px = rows[exit_bar]["price"] * (1 - slip)
        gross = units * (exit_px / entry_px - 1)
        pnl = gross - units * fee - units * (exit_px / entry_px) * fee
        trades.append({"signal_bar": i, "entry_bar": entry_bar, "exit_bar": exit_bar, "exit_reason": reason,
                       "return_pct": round(100 * pnl / units, 6), "pnl_units": round(pnl, 6), "unmarked_bars": unmarked})
        i = exit_bar
    return trades, absent


def _metrics(trades):
    if not trades:
        return {"trades": 0, "wins": 0, "win_rate": None, "mean_return_pct": None, "median_return_pct": None,
                "total_pnl_units": 0.0, "max_drawdown_units": 0.0}
    rets = [t["return_pct"] for t in trades]; cum = peak = dd = 0.0
    for t in sorted(trades, key=lambda t: (t["exit_bar"], t["market"])):
        cum += t["pnl_units"]; peak = max(peak, cum); dd = max(dd, peak - cum)
    wins = sum(1 for r in rets if r > 0)
    return {"trades": len(trades), "wins": wins, "win_rate": round(wins / len(trades), 6),
            "mean_return_pct": round(_mean(rets), 6), "median_return_pct": round(_median(rets), 6),
            "total_pnl_units": round(math.fsum(t["pnl_units"] for t in trades), 6), "max_drawdown_units": round(dd, 6)}


def run(ruleset_path) -> dict:
    rs, rs_sha = schema.load(ruleset_path)
    with no_network():
        data, fx_sha = fixtures.load()
        all_trades, absent, base_trades = [], {}, []
        for m in fixtures.MARKETS:
            rows = data[m]
            tr, ab = _simulate_market(rows, rs)
            for t in tr: t["market"] = m
            all_trades += tr
            for k, v in ab.items(): absent[k] = absent.get(k, 0) + v
            # Baseline: the same number of entries per market at random eligible bars, same exits and costs.
            rng = random.Random(int(rs_sha[:12], 16) ^ fixtures.MARKETS.index(m))
            eligible = [i for i in range(21, len(rows) - 1) if _features(rows, i)[0] is not None]
            picks = set(_sample(rng, eligible, min(len(tr), len(eligible))))
            bt, _ = _simulate_market(rows, rs, entries=picks)
            for t in bt: t["market"] = m
            base_trades += bt
    dev = [t for t in all_trades if t["signal_bar"] < SPLIT_BAR]; ev = [t for t in all_trades if t["signal_bar"] >= SPLIT_BAR]
    m_all, m_base = _metrics(all_trades), _metrics(base_trades)
    diff = None
    if m_all["trades"] and m_base["trades"]:
        diff = round(m_all["mean_return_pct"] - m_base["mean_return_pct"], 6)
    result = {
        "engine": ENGINE, "disclaimer": DISCLAIMER,
        "ruleset": {"id": rs["id"], "version": rs["version"], "sha256": rs_sha},
        "dataset": {"id": rs["dataset"], "manifest_sha256": fx_sha, "split_bar": SPLIT_BAR},
        "metrics": {"all": m_all, "development": _metrics(dev), "evaluation": _metrics(ev)},
        "baseline_random_entries": m_base,
        "mean_return_vs_baseline_pct": diff,
        "abstentions": dict(sorted(absent.items())),
        "trades": sorted(all_trades, key=lambda t: (t["market"], t["entry_bar"])),
    }
    result["digest"] = digest(result)
    return result


def digest(result: dict) -> str:
    body = {k: v for k, v in result.items() if k != "digest"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
