"""Parallel Strategy Arena: pre-registered, isolated strategy evaluations on a common historical trade store.

Extends Research Commons: entry rules use the same declarative condition grammar ({"all"/"any": [...]},
{"feature", "op", "value"}), validated fail-closed; results carry digests; nothing here can place or sign orders.

Honesty rules enforced in code:
  * Features use only trades with event_time + propagation_latency <= decision_time (point-in-time).
  * Fills are RECONSTRUCTED_FROM_TRADES (constant-product reserves after the last landed trade before the fill
    time, plus fees, tips, declared latency and probabilistic landing failure). They are not executable quotes.
  * Left-censored launches, missing reserves and missing exits are counted, never imputed.
  * Strategies needing data the dataset lacks are reported BLOCKED with the missing inputs; nothing is invented.
  * The evaluation period (chronological, after an embargo) is defined before any run and hashed; a campaign
    specification is immutable once pre-registered; every registered variant enters the multiple-testing family.
  * Results never grant runtime authority: the arena has no write path outside its campaign directory.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import math
import os
import time
import zlib
from collections import defaultdict
from pathlib import Path

from . import events, gate, stats

ENGINE = "sentinuity-arena/0.1.0"
FEATURES = {
    "age_s": "seconds since the launch was first observed (first curve trade)",
    "n_trades": "landed curve trades so far", "n_buyers": "distinct buying wallets so far",
    "curve_progress": "real SOL in the curve / 85 SOL (graduation assumption)",
    "momentum": "reserve-implied price change since the first observed trade (fraction)",
    "buy_ratio": "buys / landed trades", "organic_ratio": "distinct buyers / buys",
    "top3_buy_share": "share of buy SOL volume from the three largest buyers (holder-independence proxy)",
    "wash_share": "share of volume from wallets that bought and sold near-equal token amounts within 60 s",
    "failed_ratio": "failed / (landed + failed) trades in the last 30 s",
    "entry_impact_pct": "constant-product price impact of the paper notional at current reserves",
    "smart_wallets_in": "distinct buyers with >=3 prior closed round trips and mean realised return > +10% (as of decision time)",
}
BLOCKABLE = {"creator_history": "needs creator identity and point-in-time prior-launch outcomes (DS-003 join; outcome labels there are reconstructed ex post)",
             "funding_diversity": "needs SOL transfer / funding-source data (e.g. Helius history), not present in trade records"}
OPS = {">": lambda a, b: a > b, ">=": lambda a, b: a >= b, "<": lambda a, b: a < b, "<=": lambda a, b: a <= b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b}
INITIAL_VSOL = 30e9; GRAD_REAL_SOL = 85e9; LAMPORTS = 1e9


class ArenaError(ValueError):
    pass


# ---------------------------------------------------------------- spec + registration
def _cond(c, where, depth=0):
    if not isinstance(c, dict): raise ArenaError(f"{where}: condition must be an object")
    if set(c) in ({"all"}, {"any"}):
        items = next(iter(c.values()))
        if depth >= 2 or not isinstance(items, list) or not 1 <= len(items) <= 12: raise ArenaError(f"{where}: bad group")
        for i, it in enumerate(items): _cond(it, f"{where}[{i}]", depth + 1)
        return
    if set(c) != {"feature", "op", "value"} or c["feature"] not in FEATURES or c["op"] not in OPS or isinstance(c["value"], bool) \
            or not isinstance(c["value"], (int, float)):
        raise ArenaError(f"{where}: invalid condition {c}")


def validate_spec(spec: dict) -> dict:
    need = {"schema", "campaign_id", "dataset_id", "hypothesis_note", "decision", "costs", "latency", "exit", "split", "strategies", "curve_venues"}
    if set(spec) - need - {"notes"} or need - set(spec): raise ArenaError(f"spec keys must be exactly {sorted(need)} (+notes)")
    if spec["schema"] != "sentinuity.arena.campaign/1": raise ArenaError("schema")
    ids = set()
    for s in spec["strategies"]:
        if s["id"] in ids: raise ArenaError(f"duplicate strategy {s['id']}")
        ids.add(s["id"])
        kind = s.get("kind")
        if kind == "rule": _cond(s["entry"], s["id"])
        elif kind == "random": float(s["p"])
        elif kind == "blocked":
            if s.get("requires") not in BLOCKABLE: raise ArenaError(f"{s['id']}: unknown blocked requirement")
        else: raise ArenaError(f"{s['id']}: kind must be rule/random/blocked")
        if not s.get("hypothesis") or not s.get("falsification"): raise ArenaError(f"{s['id']}: hypothesis and falsification are required")
    if not any(s["kind"] == "random" for s in spec["strategies"]): raise ArenaError("a random-entry control is required")
    if not 0.3 <= spec["split"]["dev_fraction"] <= 0.8 or spec["split"]["embargo_s"] < 0: raise ArenaError("split")
    return spec


def spec_hash(spec) -> str:
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def preregister(spec: dict, campaign_dir) -> dict:
    validate_spec(spec)
    d = Path(campaign_dir); d.mkdir(parents=True, exist_ok=True)
    h = spec_hash(spec); p = d / "PREREGISTRATION.json"
    if p.exists():
        old = json.loads(p.read_text())
        if old["spec_sha256"] != h:
            raise ArenaError("campaign already pre-registered with a different specification; create a new campaign id (all variants stay in the family)")
        return old
    rec = {"campaign_id": spec["campaign_id"], "spec_sha256": h, "registered_at": time.time(), "engine": ENGINE,
           "experiment_ids": {s["id"]: hashlib.sha256((h + s["id"]).encode()).hexdigest()[:16] for s in spec["strategies"]},
           "spec": spec, "note": "Immutable. Evaluation period defined by split; evaluation-set hash recorded at first final run."}
    p.write_text(json.dumps(rec, indent=1))
    with open(d.parent / "ARENA_REGISTRY.jsonl", "a") as f:
        for sid, eid in rec["experiment_ids"].items():
            f.write(json.dumps({"campaign": spec["campaign_id"], "strategy": sid, "experiment_id": eid, "spec_sha256": h, "at": rec["registered_at"]}) + "\n")
    return rec


# ---------------------------------------------------------------- data access
def _side_is_buy(v):
    if isinstance(v, bool): return v
    s = str(v).strip().lower(); return s.startswith("b") or s in ("1", "true")


def bucketize(store_dir, out_dir, venues, buckets=16, yield_fn=None):
    """Stream the normalised store once, keep curve venues, split by crc32(mint) into bucket files (memory-bounded)."""
    import pyarrow as pa, pyarrow.dataset as ds, pyarrow.parquet as pq
    cols = ["event_time", "mint", "wallet", "side", "sol_lamports", "token_amount", "failed", "venue", "v_sol_reserves", "v_token_reserves", "tip_lamports"]
    parts = sorted(str(p) for p in Path(store_dir).rglob("part-*.parquet"))
    if not parts: raise ArenaError(f"no normalised parts in {store_dir}")
    dset = ds.dataset(parts, format="parquet")
    have = [c for c in cols if c in dset.schema.names]
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    writers = {}; seen_venues = set(); kept = 0
    for batch in dset.to_batches(columns=have, batch_size=500_000):
        if yield_fn: yield_fn()
        vv = batch.column("venue").to_pylist(); seen_venues.update(set(vv[:1000]))
        keep = [i for i, v in enumerate(vv) if v in venues]
        if not keep: continue
        b = batch.take(pa.array(keep)); mints = b.column("mint").to_pylist()
        idx = defaultdict(list)
        for i, m in enumerate(mints): idx[zlib.crc32(str(m).encode()) % buckets].append(i)
        for k, ii in idx.items():
            t = pa.Table.from_batches([b.take(pa.array(ii))])
            if k not in writers: writers[k] = pq.ParquetWriter(str(out / f"bucket-{k:02d}.parquet"), t.schema, compression="zstd")
            writers[k].write_table(t); kept += len(ii)
    for w in writers.values(): w.close()
    if kept == 0: raise ArenaError(f"no rows matched curve_venues {venues}; venues seen: {sorted(map(str, seen_venues))[:20]}")
    return {"rows": kept, "buckets": len(writers), "columns": have}


def _load_bucket(path):
    import pyarrow.parquet as pq
    t = pq.read_table(path).sort_by([("mint", "ascending"), ("event_time", "ascending")])
    d = {c: t.column(c).to_pylist() for c in t.column_names}
    n = t.num_rows; by_mint = defaultdict(list)
    for i in range(n): by_mint[d["mint"][i]].append(i)
    return d, by_mint


# ---------------------------------------------------------------- pass A: wallet realised round trips (point-in-time)
def wallet_closes(d, by_mint):
    out = []
    for mint, ii in by_mint.items():
        pos = {}
        for i in ii:
            if d["failed"][i]: continue
            w = d["wallet"][i]; sol = float(d["sol_lamports"][i] or 0); tok = float(d["token_amount"][i] or 0)
            if tok <= 0: continue
            p = pos.setdefault(w, [0.0, 0.0, 0.0])          # tokens held, cost, proceeds
            if _side_is_buy(d["side"][i]): p[0] += tok; p[1] += sol
            elif p[0] > 0:
                sold = min(tok, p[0]); p[2] += sol * (sold / tok); p[0] -= sold
                if p[0] <= 0.05 * (p[0] + sold) and p[1] > 0:
                    out.append((float(d["event_time"][i]), w, p[2] / p[1] - 1.0)); pos[w] = [0.0, 0.0, 0.0]
    return out


class WalletBook:
    def __init__(self, closes, latency_s):
        per = defaultdict(list)
        for t, w, r in closes: per[w].append((t + latency_s, r))
        self.t, self.cum = {}, {}
        for w, xs in per.items():
            xs.sort(); self.t[w] = [x[0] for x in xs]; c = [0.0]
            for _, r in xs: c.append(c[-1] + r)
            self.cum[w] = c

    def is_smart(self, w, at, min_closes=3, min_mean=0.10):
        ts = self.t.get(w)
        if not ts: return False
        k = bisect.bisect_right(ts, at)
        return k >= min_closes and self.cum[w][k] / k > min_mean


# ---------------------------------------------------------------- pass B: decisions, features, simulated fills
def _cp_buy(vs, vt, sol_in): return vt - vs * vt / (vs + sol_in)
def _cp_sell(vs, vt, tok_in): return vs - vs * vt / (vt + tok_in)
def _u(*parts): return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:12], 16) / float(16 ** 12)


def _eval(c, f):
    if "all" in c: return all(_eval(x, f) for x in c["all"])
    if "any" in c: return any(_eval(x, f) for x in c["any"])
    return OPS[c["op"]](f[c["feature"]], c["value"])


def decision_and_features(d, ii, spec, book):
    dec = spec["decision"]; lat = spec["latency"]
    landed = [i for i in ii if not d["failed"][i]]
    if not landed: return None, "no_landed_trades"
    first = landed[0]
    vs0, vt0 = d.get("v_sol_reserves", [None])[first] if "v_sol_reserves" in d else None, d.get("v_token_reserves", [None])[first] if "v_token_reserves" in d else None
    if vs0 is None or vt0 is None: return None, "missing_reserves"
    pre_vs = float(vs0) - (float(d["sol_lamports"][first] or 0) if _side_is_buy(d["side"][first]) else -float(d["sol_lamports"][first] or 0))
    if pre_vs > INITIAL_VSOL * 1.02: return None, "left_censored_launch_not_observed"
    t0 = float(d["event_time"][first])
    if len(landed) < dec["min_trades"]: return None, "too_few_trades"
    k_idx = landed[dec["min_trades"] - 1]
    t_dec = float(d["event_time"][k_idx]) + lat["propagation_s"]
    if t_dec - t0 > dec["max_age_s"]: return None, "decision_after_max_age"
    known = [i for i in ii if float(d["event_time"][i]) + lat["propagation_s"] <= t_dec]
    kl = [i for i in known if not d["failed"][i]]
    vs, vt = d["v_sol_reserves"][kl[-1]], d["v_token_reserves"][kl[-1]]
    if vs is None or vt is None: return None, "missing_reserves"
    vs, vt = float(vs), float(vt)
    buys = [i for i in kl if _side_is_buy(d["side"][i])]
    buyers = defaultdict(float)
    for i in buys: buyers[d["wallet"][i]] += float(d["sol_lamports"][i] or 0)
    vol = sum(float(d["sol_lamports"][i] or 0) for i in kl) or 1.0
    wash_w = set(); last_buy = {}
    for i in kl:
        w = d["wallet"][i]; tok = float(d["token_amount"][i] or 0); t = float(d["event_time"][i])
        if _side_is_buy(d["side"][i]): last_buy[w] = (t, tok)
        elif w in last_buy and t - last_buy[w][0] <= 60 and tok > 0 and abs(tok - last_buy[w][1]) <= 0.05 * tok: wash_w.add(w)
    recent = [i for i in known if float(d["event_time"][i]) >= t_dec - 30]
    notional = spec["costs"]["notional_sol"] * LAMPORTS
    p_now, p0 = vs / vt, (float(vs0) / float(vt0))
    f = {"age_s": t_dec - t0, "n_trades": len(kl), "n_buyers": len(buyers),
         "curve_progress": max(0.0, vs - INITIAL_VSOL) / GRAD_REAL_SOL, "momentum": p_now / p0 - 1.0,
         "buy_ratio": len(buys) / len(kl), "organic_ratio": (len(buyers) / len(buys)) if buys else 0.0,
         "top3_buy_share": (sum(sorted(buyers.values(), reverse=True)[:3]) / (sum(buyers.values()) or 1.0)) if buyers else 1.0,
         "wash_share": sum(float(d["sol_lamports"][i] or 0) for i in kl if d["wallet"][i] in wash_w) / vol,
         "failed_ratio": (sum(1 for i in recent if d["failed"][i]) / len(recent)) if recent else 0.0,
         "entry_impact_pct": 100.0 * (1 - (_cp_buy(vs, vt, notional) / notional) / (vt / vs)),
         "smart_wallets_in": sum(1 for w in buyers if book.is_smart(w, t_dec))}
    return {"t0": t0, "t_dec": t_dec, "k_last_known": kl[-1], "features": f}, None


def simulate(d, ii, decision, spec, exp_id, mint):
    co, lat, ex = spec["costs"], spec["latency"], spec["exit"]
    t_fill = decision["t_dec"] + lat["execution_s"]
    landed = [i for i in ii if not d["failed"][i]]
    times = [float(d["event_time"][i]) for i in landed]
    k = bisect.bisect_right(times, t_fill) - 1
    if k < 0: return {"status": "NO_FILL_STATE"}
    fr = decision["features"]["failed_ratio"]
    tip_cost = co["priority_tip_sol"] + co["network_fee_sol"]
    if _u("land", exp_id, mint) < fr * co["landing_failure_scale"]:
        return {"status": "FAILED_FILL", "return_pct": -100.0 * tip_cost / co["notional_sol"], "pnl_sol": -tip_cost, "t_entry": t_fill}
    vs, vt = float(d["v_sol_reserves"][landed[k]]), float(d["v_token_reserves"][landed[k]])
    notional = co["notional_sol"] * LAMPORTS
    tokens = _cp_buy(vs, vt, notional * (1 - co["curve_fee_bps"] / 1e4))
    t_end = t_fill + ex["max_hold_s"]; reason, value, t_exit, flags = None, None, None, []
    last = landed[k]
    for j in range(k + 1, len(landed)):
        t = times[j]
        if t - float(d["event_time"][last]) > ex["stale_s"]: flags.append("STALE_GAP_EXIT"); break
        last = landed[j]
        if t < t_fill + lat["exit_check_s"]: continue
        vs2, vt2 = float(d["v_sol_reserves"][last]), float(d["v_token_reserves"][last])
        val = _cp_sell(vs2, vt2, tokens) * (1 - co["curve_fee_bps"] / 1e4)
        r = val / notional - 1
        if r * 100 >= ex["take_profit_pct"]: reason, value, t_exit = "take_profit", val, t; break
        if r * 100 <= -ex["stop_loss_pct"]: reason, value, t_exit = "stop_loss", val, t; break
        if t >= t_end: reason, value, t_exit = "time", val, t; break
    if value is None:
        vs2, vt2 = float(d["v_sol_reserves"][last]), float(d["v_token_reserves"][last])
        value = _cp_sell(vs2, vt2, tokens) * (1 - co["curve_fee_bps"] / 1e4); t_exit = float(d["event_time"][last])
        reason = "last_state_" + ("stale" if flags else "end_of_curve_data"); flags.append("EXIT_AT_LAST_STATE")
    pnl = (value - notional) / LAMPORTS - 2 * tip_cost
    return {"status": "CLOSED", "return_pct": 100 * pnl / co["notional_sol"], "pnl_sol": pnl, "t_entry": t_fill, "t_exit": t_exit,
            "exit_reason": reason, "flags": flags, "price_basis": "RECONSTRUCTED_FROM_TRADES"}


# ---------------------------------------------------------------- campaign run
def run(spec: dict, campaign_dir, store_dir, *, mode="final", register=gate.REGISTER, state=None, buckets=16, yield_fn=None, work_dir=None):
    prereg = preregister(spec, campaign_dir)
    ds_id = spec["dataset_id"]
    _, by_id = gate._load(register)
    data_class = (by_id.get(ds_id) or {}).get("data_class")
    dec = gate.decide(ds_id, "experiment_campaign", register=register, state=state).require()
    cdir = Path(campaign_dir); t_start = time.time()
    work = Path(work_dir or (Path(store_dir).parent / f"_arena_buckets_{spec['campaign_id']}"))
    bk = bucketize(store_dir, work, set(spec["curve_venues"]), buckets=buckets, yield_fn=yield_fn)
    files = sorted(work.glob("bucket-*.parquet"))
    closes = []
    for f in files:
        if yield_fn: yield_fn()
        d, bm = _load_bucket(f); closes += wallet_closes(d, bm)
    book = WalletBook(closes, spec["latency"]["propagation_s"])
    decisions, abstain = [], defaultdict(int)
    for f in files:
        if yield_fn: yield_fn()
        d, bm = _load_bucket(f)
        for mint, ii in bm.items():
            dd, why = decision_and_features(d, ii, spec, book)
            if dd is None: abstain[why] += 1; continue
            dd["mint"] = mint; dd["_bucket"] = f.name; decisions.append(dd)
    if not decisions: raise ArenaError(f"no eligible decisions; abstentions {dict(abstain)}")
    decisions.sort(key=lambda x: (x["t_dec"], x["mint"]))
    tmin, tmax = decisions[0]["t_dec"], decisions[-1]["t_dec"]
    t_split = tmin + spec["split"]["dev_fraction"] * (tmax - tmin); t_eval = t_split + spec["split"]["embargo_s"]
    for x in decisions: x["period"] = "dev" if x["t_dec"] < t_split else ("embargo" if x["t_dec"] < t_eval else "eval")
    eval_set = [(x["mint"], round(x["t_dec"], 3)) for x in decisions if x["period"] == "eval"]
    eval_hash = hashlib.sha256(json.dumps(eval_set).encode()).hexdigest()
    marker = cdir / "EVAL_SET.json"
    if marker.exists():
        if json.loads(marker.read_text())["eval_set_sha256"] != eval_hash: raise ArenaError("evaluation set changed since it was frozen")
    elif mode == "final":
        marker.write_text(json.dumps({"eval_set_sha256": eval_hash, "n": len(eval_set), "t_split": t_split, "t_eval": t_eval, "frozen_at": time.time()}))
    periods = ("dev",) if mode == "dev" else ("dev", "eval")
    # simulate per strategy, bucket by bucket (bounded memory)
    by_bucket = defaultdict(list)
    for x in decisions:
        if x["period"] in periods: by_bucket[x["_bucket"]].append(x)
    ledgers = cdir / "ledgers"; ledgers.mkdir(exist_ok=True)
    res = {s["id"]: {"dev": [], "eval": [], "failed_fills": 0, "considered": 0, "entered": 0, "exit_flags": defaultdict(int)} for s in spec["strategies"] if s["kind"] != "blocked"}
    lf = {sid: open(ledgers / f"{sid}.jsonl", "w") for sid in res}
    for f in files:
        if f.name not in by_bucket: continue
        if yield_fn: yield_fn()
        d, bm = _load_bucket(f)
        events.emit("evidence>arena", "bucket", f"{spec['campaign_id']} {f.name} {len(by_bucket[f.name])} decisions", state=state)
        for x in by_bucket[f.name]:
            for s in spec["strategies"]:
                if s["kind"] == "blocked": continue
                sid = s["id"]; eid = prereg["experiment_ids"][sid]; r = res[sid]; r["considered"] += 1
                enter = (_u("rand", eid, x["mint"]) < float(s["p"])) if s["kind"] == "random" else _eval(s["entry"], x["features"])
                if not enter: continue
                sim = simulate(d, bm[x["mint"]], x, spec, eid, x["mint"]); r["entered"] += 1
                if sim["status"] == "FAILED_FILL": r["failed_fills"] += 1
                if sim["status"] == "NO_FILL_STATE": r["exit_flags"]["NO_FILL_STATE"] += 1; continue
                for fl in sim.get("flags", []): r["exit_flags"][fl] += 1
                r[x["period"]].append((x["t_dec"], sim["return_pct"], sim["pnl_sol"]))
                lf[sid].write(json.dumps({"experiment_id": eid, "mint": x["mint"], "period": x["period"], "t_decision": x["t_dec"],
                                          "features": {k: round(v, 6) for k, v in x["features"].items()}, **sim}, default=str) + "\n")
    for h in lf.values(): h.close()
    result = _summarise(spec, prereg, res, decisions, abstain, eval_hash, mode, dec, data_class, bk, t_start, cdir)
    events.emit("arena>council", "result", f"{spec['campaign_id']} {mode} digest {result['digest'][:12]}", state=state)
    return result


def _summarise(spec, prereg, res, decisions, abstain, eval_hash, mode, dec, data_class, bk, t_start, cdir):
    control = next(s["id"] for s in spec["strategies"] if s["kind"] == "random")
    period = "eval" if mode == "final" else "dev"
    out = {}
    ctrl = [r for _, r, _ in sorted(res[control][period])]
    pv = {}
    for sid, r in res.items():
        xs = sorted(r[period]); rets = [v for _, v, _ in xs]; pn = [p for _, _, p in xs]
        dev = sorted(r["dev"]); folds = []
        if dev:
            q = max(1, len(dev) // 4)
            for i in range(4):
                seg = dev[i * q:(i + 1) * q] if i < 3 else dev[3 * q:]
                folds.append(stats.mean([v for _, v, _ in seg]) if seg else None)
        m = {"n": len(rets), "mean_return_pct": stats.mean(rets), "median_return_pct": (sorted(rets)[len(rets) // 2] if rets else None),
             "win_rate": (sum(1 for v in rets if v > 0) / len(rets)) if rets else None, "total_pnl_sol": math.fsum(pn),
             "max_drawdown_sol": stats.max_drawdown(pn), "ci95_mean": stats.bootstrap_ci(rets, seed=7),
             "dev_walk_forward_fold_means": folds, "considered": r["considered"], "entered": r["entered"],
             "failed_fills": r["failed_fills"], "exit_flags": dict(r["exit_flags"])}
        if sid != control: pv[sid] = stats.p_better_than(rets, ctrl)
        out[sid] = m
    q = stats.benjamini_hochberg(pv)
    n_trials = len([s for s in spec["strategies"] if s["kind"] != "blocked"])
    for sid in out:
        out[sid]["p_vs_random"] = pv.get(sid); out[sid]["q_bh"] = q.get(sid)
        out[sid]["deflated_sharpe"] = stats.deflated_sharpe([v for _, v, _ in sorted(res[sid][period])], n_trials)
    # PBO over 8 chronological blocks spanning all simulated periods
    alltimes = sorted(t for r in res.values() for per in ("dev", "eval") for t, _, _ in r[per])
    pbo = None
    if alltimes:
        edges = [alltimes[int(i * (len(alltimes) - 1) / 8)] for i in range(9)]
        blocks = {}
        for sid, r in res.items():
            xs = sorted(r["dev"] + r["eval"]); bl = []
            for b in range(8):
                seg = [v for t, v, _ in xs if edges[b] <= t < edges[b + 1] or (b == 7 and t == edges[8])]
                bl.append(stats.mean(seg) if seg else None)
            blocks[sid] = bl
        pbo = stats.pbo_cscv(blocks)
    blocked = {s["id"]: {"status": "BLOCKED", "requires": s["requires"], "why": BLOCKABLE[s["requires"]]} for s in spec["strategies"] if s["kind"] == "blocked"}
    result = {"engine": ENGINE, "campaign_id": spec["campaign_id"], "spec_sha256": prereg["spec_sha256"], "mode": mode, "reported_period": period,
              "dataset": {"id": spec["dataset_id"], "data_class": data_class, "gate": list(dec.reasons), "obligations": list(dec.obligations),
                          "verification_sha256": dec.verification_sha256},
              "evidence_label": "SYNTHETIC_TEST_FIXTURE - not evidence" if data_class == "synthetic_test_fixture" else "REAL HISTORICAL TRADE RECORDS (fills reconstructed, not executable quotes)",
              "decisions": {"eligible": len(decisions), "by_period": {p: sum(1 for x in decisions if x["period"] == p) for p in ("dev", "embargo", "eval")},
                            "abstentions": dict(abstain)}, "eval_set_sha256": eval_hash, "bucketing": bk,
              "strategies": out, "blocked": blocked, "multiple_testing": {"family_size": n_trials, "method": "Benjamini-Hochberg on one-sided bootstrap p vs random control"},
              "pbo": pbo, "runtime_s": round(time.time() - t_start, 2),
              "authority": "NONE: arena results cannot change runtime configuration, policies, budgets or the execution path"}
    result["digest"] = hashlib.sha256(json.dumps({k: v for k, v in result.items() if k != "runtime_s"}, sort_keys=True, default=str).encode()).hexdigest()
    (cdir / f"RESULT_{mode}.json").write_text(json.dumps(result, indent=1, default=str))
    return result
