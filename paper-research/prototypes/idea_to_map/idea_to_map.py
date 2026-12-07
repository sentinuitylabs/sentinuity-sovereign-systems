#!/usr/bin/env python3
"""Idea to map: follow one shared trade idea into a paper replay and onto a strategy map.
PROTOTYPE R5.1 (7 Dec 2026). Offline, standard library only, SYNTHETIC fixtures generated locally.

    python idea_to_map.py demo --out DIR [--seed 20261207]

Question it answers: "Someone shares a trade idea. What would it take to trust it?"

Steps (each writes to DIR):
  1. capture    one timestamped sample setup into the Public Setup Register (+ register_calls.sql extension)
  2. normalise  instrument, direction, entry range, invalidation, horizon; ambiguity, edits and disclosed
                interests stay visible as flags; anything unstated makes the call ineligible (with a reason)
  3. velocity   unique-source mentions per hour vs the instrument's own same-hour baseline; reposts and
                overlapping accounts are deduplicated. Shown for context only: it never triggers anything.
  4. freeze     replay inputs as canonical JSON + sha256 in an immutable table (UPDATE/DELETE abort)
  5. replay     fixed paper replay of version 1 (as first published), vs a matched benchmark after costs
  6. record     the source's eligible calls vs matched benchmarks: sample size, coverage, interval
  7. map        day-of-week x hour map (display time zone switchable; the UTC test window never changes),
                hours observed / usable / signals / resolved kept apart, sparse cells grey, drill-down

Every external call is a HYPOTHESIS for human review. Source ranking and mention spikes are never used
for automatic entry. No network, no keys, no wallet, no orders. Future adapters (stocks, forex, DeFi,
NFT) are not built and are labelled as such.
"""
from __future__ import annotations

import argparse, bisect, csv, hashlib, html, io, json, math, os, random, re, sqlite3, statistics, sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
PROTO = os.path.dirname(HERE)
VERSION = "IDEA_TO_MAP_PROTOTYPE_R5_1_20261207"
UTC = timezone.utc

WINDOW_START = datetime(2026, 11, 1, tzinfo=UTC)          # test window (publication times), fixed in UTC
WINDOW_END = datetime(2026, 12, 1, tzinfo=UTC)
DATA_START = datetime(2026, 10, 24, tzinfo=UTC)           # warm-up for baselines and regimes
DATA_END = datetime(2026, 12, 5, tzinfo=UTC)              # room for the longest horizon to resolve
BAR = 300                                                  # 5-minute bars
SAMPLE_PUBLISHED = datetime(2026, 11, 24, 21, 14, 5, tzinfo=UTC)
DISPLAY_TZS = ["UTC", "Australia/Sydney", "America/New_York"]
REGIMES = ["all", "trend up", "range", "trend down"]
RULES = {"latency_sec": 60, "max_entry_window_sec": 6 * 3600, "usable_bars_per_hour": 10,
         "regime": "24h close-to-close momentum: > +1.5% trend up, < -1.5% trend down, else range",
         "sparse_below_resolved": 3, "verdict_min_resolved": 20}
COSTS = {"fee_bps_per_side": 10.0, "slippage_bps_per_side": 15.0}
SYMBOLS = {"SOL": "SOL/USDC", "$SOL": "SOL/USDC", "SOLANA": "SOL/USDC"}
DEFERRED_ADAPTERS = ["stocks", "forex", "DeFi", "NFT"]


def iso(dt):
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# ----------------------------------------------------------------------------------------------- fixtures
GAPS = [("2026-11-06T03:00:00Z", "2026-11-06T09:40:00Z"), ("2026-11-13T19:15:00Z", "2026-11-13T21:05:00Z"),
        ("2026-11-19T00:00:00Z", "2026-11-19T02:30:00Z"), ("2026-11-27T10:00:00Z", "2026-11-27T16:30:00Z")]
SAMPLE_PATH = [(-2.0, 241.6), (0.0, 241.0), (1.5, 239.3), (6.0, 240.6), (24.0, 242.8), (36.0, 241.9), (48.0, 244.1), (50.0, 244.0)]


def make_prices(seed):
    """SYNTHETIC SOL/USDC 5-minute bars. Deterministic for a seed. Missing bars model provider gaps."""
    rnd = random.Random(seed)
    n = int((DATA_END - DATA_START).total_seconds() // BAR)
    drift_choices = [0.0011, -0.0010, 0.0, 0.0, 0.0004, -0.0004]
    rets, i = [], 0
    while i < n:
        seg = rnd.randint(int(1.5 * 288), 4 * 288)
        d = rnd.choice(drift_choices) / 12.0
        vol = 0.0019 * (1.6 if rnd.random() < 0.25 else 1.0)
        for _ in range(min(seg, n - i)):
            rets.append(d + rnd.gauss(0, vol)); i += 1
    p, closes = 236.0, []
    for r in rets:
        p *= math.exp(r); closes.append(p)
    ts = [DATA_START + timedelta(seconds=BAR * (k + 1)) for k in range(n)]   # bar close times
    # deterministic path around the sample idea so the walkthrough is reproducible
    def idx(dt): return int((dt - DATA_START).total_seconds() // BAR) - 1
    i0 = idx(SAMPLE_PUBLISHED + timedelta(hours=SAMPLE_PATH[0][0])); i1 = idx(SAMPLE_PUBLISHED + timedelta(hours=SAMPLE_PATH[-1][0]))
    k0 = SAMPLE_PATH[0][1] / closes[i0]
    for k in range(0, i0 + 1): closes[k] *= k0
    k1 = SAMPLE_PATH[-1][1] / closes[i1]
    for k in range(i1, n): closes[k] *= k1
    for k in range(i0, i1 + 1):
        h = (ts[k] - SAMPLE_PUBLISHED).total_seconds() / 3600
        for (ha, pa), (hb, pb) in zip(SAMPLE_PATH, SAMPLE_PATH[1:]):
            if ha <= h <= hb:
                closes[k] = pa + (pb - pa) * (h - ha) / (hb - ha) + rnd.gauss(0, 0.12); break
    gaps = [(parse_iso(a), parse_iso(b)) for a, b in GAPS]
    rows, prev = [], closes[0]
    for k in range(n):
        c = closes[k]; o = prev; prev = c
        in_sample = SAMPLE_PUBLISHED - timedelta(hours=3) <= ts[k] <= SAMPLE_PUBLISHED + timedelta(hours=51)
        if any(a <= ts[k] < b for a, b in gaps) or (rnd.random() < 0.004 and not in_sample):
            continue
        hi = max(o, c) * (1 + abs(rnd.gauss(0, 0.0007))); lo = min(o, c) * (1 - abs(rnd.gauss(0, 0.0007)))
        hr = ts[k].hour
        vol_usd = 1.2e6 * (1.0 + 0.9 * math.exp(-((hr - 16) % 24 - 0) ** 2 / 30.0)) * math.exp(rnd.gauss(0, 0.35))
        rows.append((iso(ts[k]), round(o, 4), round(hi, 4), round(lo, 4), round(c, 4), round(vol_usd, 0)))
    # the sample walkthrough needs complete data around its replay
    return rows


def prices_csv(rows):
    buf = io.StringIO(); w = csv.writer(buf, lineterminator="\n")
    w.writerow(["bar_close_utc", "open", "high", "low", "close", "volume_usd"]); w.writerows(rows)
    return buf.getvalue()


class Bars:
    def __init__(self, rows):
        self.t = [parse_iso(r[0]) for r in rows]
        self.o = [r[1] for r in rows]; self.h = [r[2] for r in rows]; self.l = [r[3] for r in rows]
        self.c = [r[4] for r in rows]; self.v = [r[5] for r in rows]
        self.ts = [x.timestamp() for x in self.t]

    def first_after(self, dt):
        return bisect.bisect_right(self.ts, dt.timestamp())   # first bar CLOSING after dt

    def close_at(self, dt):
        i = bisect.bisect_right(self.ts, dt.timestamp()) - 1
        return self.c[i] if i >= 0 else None

    def complete(self, a, b, max_gap_sec=900):
        """True if no stretch longer than max_gap_sec (15 min = 3 bars) lacks a bar anywhere in (a, b]."""
        i, j = bisect.bisect_right(self.ts, a.timestamp()), bisect.bisect_right(self.ts, b.timestamp())
        pts = [a.timestamp()] + self.ts[i:j] + [b.timestamp()]
        return all(y - x <= max_gap_sec for x, y in zip(pts, pts[1:]))

    def regime(self, dt):
        now, past = self.close_at(dt), self.close_at(dt - timedelta(hours=24))
        if now is None or past is None:
            return "unknown"
        m = now / past - 1
        return "trend up" if m > 0.015 else ("trend down" if m < -0.015 else "range")


# ------------------------------------------------------------------------------------- synthetic sources
def fmt_price(x):
    return "%.2f" % x


def make_call_text(rnd, direction, entry, width, ambiguous, inval, horizon_h, disclosed, missing):
    sym = rnd.choice(["SOL", "$SOL", "SOL", "Solana"]) if missing != "instrument" else "this one"
    verb = "Long" if direction == "long" else "Short"
    if ambiguous:
        e = "around %s" % fmt_price(entry)
    else:
        lo, hi = (entry - width, entry) if direction == "long" else (entry, entry + width)
        e = "entry %s-%s" % (fmt_price(lo), fmt_price(hi))
    parts = ["%s %s %s." % (verb, sym, e)]
    if missing != "invalidation":
        parts.append(("Out if it loses %s." if direction == "long" else "Invalid above %s.") % fmt_price(inval))
    if missing != "horizon":
        parts.append("Giving it %s." % (("%dh" % horizon_h) if horizon_h < 72 else ("%dd" % (horizon_h // 24))))
    if disclosed:
        parts.append(rnd.choice(["(I hold some SOL)", "(already long, disclosure)"]))
    return " ".join(parts)


def normalise(text):
    """Text -> stated fields. Uses the text only (never prices), so it cannot look ahead."""
    t = text.strip(); up = t.upper(); flags = []
    inst = None
    for k, v in SYMBOLS.items():
        if re.search(r"(?<![A-Z$])" + re.escape(k) + r"(?![A-Z])", up):
            inst = v; break
    direction = "long" if re.search(r"\b(long|buy)\b", t, re.I) else ("short" if re.search(r"\b(short|sell)\b", t, re.I) else None)
    lo = hi = None
    m = re.search(r"entry\s+(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)", t, re.I)
    if m:
        lo, hi = sorted((float(m.group(1)), float(m.group(2))))
    else:
        m = re.search(r"around\s+(\d+(?:\.\d+)?)", t, re.I)
        if m:
            x = float(m.group(1)); lo, hi = round(x * 0.9975, 4), round(x * 1.0025, 4)
            flags.append("AMBIGUOUS_ENTRY: 'around %s' read as +/-0.25%%" % m.group(1))
    inval = None
    m = re.search(r"(?:loses|invalid (?:below|above)|stop(?: at)?)\s+(\d+(?:\.\d+)?)", t, re.I)
    if m:
        inval = float(m.group(1))
    hz = None
    m = re.search(r"giving it\s+(\d+)\s*(h|d)\b", t, re.I)
    if m:
        hz = int(m.group(1)) * (3600 if m.group(2).lower() == "h" else 86400)
    if re.search(r"\(i hold|already long|disclosure", t, re.I):
        flags.append("DISCLOSED_INTEREST")
    missing = [k for k, v in (("instrument", inst), ("direction", direction), ("entry", lo), ("invalidation", inval), ("horizon", hz)) if v is None]
    reason = ("NOT_STATED: " + ", ".join(missing)) if missing else None
    if not missing:
        if direction == "long" and not inval < lo: reason = "INCONSISTENT: invalidation not below entry"
        if direction == "short" and not inval > hi: reason = "INCONSISTENT: invalidation not above entry"
    return {"instrument": inst, "direction": direction, "entry_low": lo, "entry_high": hi, "invalidation": inval,
            "horizon_sec": hz, "flags": flags, "eligible": reason is None, "ineligible_reason": reason}


def make_sources_and_calls(rnd, bars):
    """~600 synthetic calls from 24 synthetic sources across the window, plus the featured sample."""
    sources = ["synthetic_%s" % c for c in "ABCDEFGHIJKLMNOPQRSTUVWX"]
    cluster = {s: "op_%s" % s[-1] for s in sources}
    cluster["synthetic_B"] = "op_A"                   # an overlapping account run by the same operator as A
    weights = [0.35 if h in range(2, 8) else (1.6 if h in range(12, 23) else 1.0) for h in range(24)]
    calls = []
    total_h = int((WINDOW_END - WINDOW_START).total_seconds() // 3600)
    for k in range(600):
        while True:
            hh = rnd.randrange(total_h)
            t = WINDOW_START + timedelta(hours=hh, seconds=rnd.randrange(3600))
            if rnd.random() < weights[t.hour] / 1.6:
                break
        src = rnd.choice(sources[2:]) if rnd.random() < 0.95 else rnd.choice(["synthetic_A", "synthetic_B"])
        calls.append(synth_call(rnd, bars, src, t))
    for d in (-21, -18, -16, -13, -11, -9, -8, -6, -4, -3, -2, 2, 3):   # the featured source's own history
        t = SAMPLE_PUBLISHED + timedelta(days=d, minutes=rnd.randrange(-300, 300))
        if WINDOW_START <= t < WINDOW_END:
            calls.append(synth_call(rnd, bars, "synthetic_A", t))
    sample = {"source": "synthetic_A", "published": SAMPLE_PUBLISHED,
              "text": "SOL holding up well here. Long around 239, out if it loses 233. Giving it 24h. (I hold some SOL)",
              "edit": {"at": SAMPLE_PUBLISHED + timedelta(minutes=18),
                       "text": "SOL holding up well here. Long around 239, out if it loses 233. Giving it 48h. (I hold some SOL)",
                       "changed": ["horizon_sec"]}, "featured": True}
    calls.append(sample)
    calls.sort(key=lambda c: c["published"])
    return sources, cluster, calls


def synth_call(rnd, bars, src, t):
    p = bars.close_at(t) or 240.0
    direction = "long" if rnd.random() < 0.6 else "short"
    off = rnd.uniform(0.0, 0.012) * p; width = rnd.uniform(0.003, 0.008) * p
    entry = p - off if direction == "long" else p + off
    stopd = rnd.uniform(0.015, 0.04) * p
    inval = (entry - width - stopd) if direction == "long" else (entry + width + stopd)
    r = rnd.random()
    missing = "invalidation" if r < 0.08 else ("horizon" if r < 0.12 else ("instrument" if r < 0.15 else None))
    text = make_call_text(rnd, direction, entry, width, rnd.random() < 0.3, inval, rnd.choice([6, 12, 24, 24, 48, 72]),
                          rnd.random() < 0.15, missing)
    c = {"source": src, "published": t, "text": text, "featured": False}
    if rnd.random() < 0.06:
        c["edit"] = {"at": t + timedelta(minutes=rnd.randrange(5, 240)), "text": (text + " Edit: tightened.")[:300], "changed": ["note"]}
    return c


def make_mentions(rnd, cluster):
    """SYNTHETIC mention stream for SOL/USDC with reposts, overlapping accounts and one burst near the sample."""
    accounts = ["acct_%03d" % i for i in range(140)]
    acl = {a: "cl_%03d" % i for i, a in enumerate(accounts)}
    for a in accounts[10:14]: acl[a] = "cl_010"            # four accounts, one operator
    for a in accounts[40:43]: acl[a] = "cl_040"
    out, mid = [], 0
    t = DATA_START
    while t < DATA_END:
        hr = t.hour
        lam = 3.0 + 2.5 * math.exp(-((hr - 16) % 24) ** 2 / 40.0)
        dh = (t - SAMPLE_PUBLISHED).total_seconds() / 3600
        burst_unique = 0.0; burst_repost = 0.0
        if -1.5 <= dh <= 4:
            shape = math.exp(-((dh - 0.5) ** 2) / 2.2)
            burst_unique = 13.0 * shape; burst_repost = 38.0 * shape
        n_orig = poisson(rnd, lam + burst_unique); n_rep = poisson(rnd, lam * 0.6 + burst_repost)
        recent = [m for m in out[-80:] if m[4] is None]
        for _ in range(n_orig):
            mid += 1; a = rnd.choice(accounts)
            out.append((mid, "SOL/USDC", a, acl[a], None, t + timedelta(seconds=rnd.randrange(3600))))
        for _ in range(n_rep):
            if not recent: break
            mid += 1; a = rnd.choice(accounts); orig = rnd.choice(recent)
            out.append((mid, "SOL/USDC", a, acl[a], orig[0], t + timedelta(seconds=rnd.randrange(3600))))
        t += timedelta(hours=1)
    return [(m[0], m[1], m[2], m[3], iso(m[5]), m[4]) for m in out]


def poisson(rnd, lam):
    if lam <= 0: return 0
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rnd.random()
        if p <= L: return k
        k += 1


# ------------------------------------------------------------------------------------------ register
def open_register(path):
    if os.path.exists(path): os.remove(path)
    db = sqlite3.connect(path)
    db.executescript(open(os.path.join(PROTO, "public_setup_register", "schema.sql"), encoding="utf-8").read())
    db.executescript(open(os.path.join(HERE, "register_calls.sql"), encoding="utf-8").read())
    return db


def capture(db, c, captured_at, cluster):
    """One sighting + snapshot + call (version 1 = as published). Publication time is copied, never inferred."""
    key = "synthetic://%s/%s" % (c["source"], iso(c["published"]))
    now = iso(captured_at)
    cur = db.execute("INSERT INTO psr_setup(canonical_key, kind, title, family, markets, venue, timeframe, created_by, created_at_utc, first_seen_utc, last_seen_utc)"
                     " VALUES(?,?,?,?,?,?,?,?,?,?,?)", (key, "post", "Shared idea by @%s" % c["source"], "other", "SOL/USDC spot",
                                                         "SYNTHETIC", None, "idea_to_map.demo", now, now, now))
    sid = cur.lastrowid
    cur = db.execute("INSERT INTO psr_sighting(setup_id, raw_url, canonical_url, platform, access_mode, entered_by, captured_at_utc, capture_clock, source_published_at_utc, source_edited_at_utc)"
                     " VALUES(?,?,?,?,?,?,?,?,?,?)", (sid, key, key, "SYNTHETIC", "manual_intake", "demo operator", now,
                                                      "fixture clock (synthetic)", iso(c["published"]), iso(c["edit"]["at"]) if c.get("edit") else None))
    gid = cur.lastrowid
    cur = db.execute("INSERT INTO psr_snapshot(sighting_id, content_sha256, excerpt, excerpt_offset, captured_at_utc) VALUES(?,?,?,?,?)",
                     (gid, sha256_text(c["text"]), c["text"][:300], 0, now))
    snap = cur.lastrowid
    n = normalise(c["text"])
    flags = list(n["flags"]) + (["EDITED_LATER: %s" % ",".join(c["edit"]["changed"])] if c.get("edit") else [])
    cur = db.execute("INSERT INTO psr_call(setup_id, snapshot_id, source_handle, source_cluster, source_published_at_utc, version_no, raw_text, instrument, direction,"
                     " entry_low, entry_high, invalidation, horizon_sec, flags, eligible, ineligible_reason) VALUES(?,?,?,?,?,1,?,?,?,?,?,?,?,?,?,?)",
                     (sid, snap, "@" + c["source"], cluster[c["source"]], iso(c["published"]), c["text"], n["instrument"], n["direction"],
                      n["entry_low"], n["entry_high"], n["invalidation"], n["horizon_sec"], json.dumps(flags), int(n["eligible"]), n["ineligible_reason"]))
    cid = cur.lastrowid
    if c.get("edit"):
        db.execute("INSERT INTO psr_call_edit(call_id, source_edited_at_utc, edited_text, changed_fields) VALUES(?,?,?,?)",
                   (cid, iso(c["edit"]["at"]), c["edit"]["text"], json.dumps(c["edit"]["changed"])))
    return cid


# ------------------------------------------------------------------------------------------ velocity
def velocity(mentions, center, hours_before=36, hours_after=12):
    """Per hour: raw mentions, unique-source mentions (reposts dropped, accounts collapsed to their operator
    cluster), and the instrument's own baseline (median unique count at the same UTC hour over the prior 7 days)."""
    raw, uniq = Counter(), defaultdict(set)
    for mid, inst, acct, cl, ts, rep in mentions:
        h = parse_iso(ts).replace(minute=0, second=0)
        raw[h] += 1
        if rep is None:
            uniq[h].add(cl)
    start = center.replace(minute=0, second=0) - timedelta(hours=hours_before)
    series = []
    for k in range(hours_before + hours_after + 1):
        h = start + timedelta(hours=k)
        base = [len(uniq.get(h - timedelta(days=d), ())) for d in range(1, 8)]
        b = statistics.median(base)
        q = sorted(base)
        series.append({"hour_utc": iso(h), "raw": raw.get(h, 0), "unique": len(uniq.get(h, ())), "baseline": b,
                       "base_lo": q[1], "base_hi": q[5], "ratio": round(len(uniq.get(h, ())) / max(b, 1.0), 2)})
    return series


# ------------------------------------------------------------------------------------------ replay
def freeze_inputs(db, cid, bars_sha, frozen_at):
    r = db.execute("SELECT call_id, source_handle, source_published_at_utc, version_no, raw_text, instrument, direction, entry_low, entry_high,"
                   " invalidation, horizon_sec, flags, eligible, ineligible_reason FROM psr_call WHERE call_id=?", (cid,)).fetchone()
    keys = ["call_id", "source_handle", "source_published_at_utc", "version_no", "raw_text", "instrument", "direction", "entry_low",
            "entry_high", "invalidation", "horizon_sec", "flags", "eligible", "ineligible_reason"]
    call = dict(zip(keys, r)); call["flags"] = json.loads(call["flags"]); call["eligible"] = bool(call["eligible"])
    inputs = {"schema": "idea_to_map.replay_inputs.v1", "call": call,
              "rules": dict(RULES, fill="first 5-minute bar after publication+latency whose range touches the entry range, within min(horizon, 6h);"
                            " long fills at min(bar open, entry_high), short at max(bar open, entry_low)",
                            stop="long: bar low <= invalidation exits at invalidation; short: bar high >= invalidation; a stop in the fill bar counts",
                            time_exit="close of the last bar at or before publication+latency+horizon",
                            gap="any stretch longer than 15 minutes without a bar between publication and exit -> UNRESOLVED_DATA_GAP"),
              "costs": COSTS,
              "benchmark": {"kind": "matched", "rule": "same instrument and direction; market entry at the open of the first bar after"
                            " publication+latency; exit at the same horizon; same costs",
                            "scoring": "intent-to-treat: an idea that never fills scores 0% against the benchmark's return"},
              "data": {"fixture": "SOL/USDC 5-minute bars, SYNTHETIC", "bars_sha256": bars_sha, "test_window_utc": [iso(WINDOW_START), iso(WINDOW_END)]}}
    text = canon(inputs); digest = sha256_text(text)
    db.execute("INSERT INTO psr_replay_input(call_id, inputs_json, inputs_sha256, frozen_at_utc) VALUES(?,?,?,?)", (cid, text, digest, iso(frozen_at)))
    return inputs, digest


def apply_costs(direction, entry, exit_):
    s = COSTS["slippage_bps_per_side"] / 1e4; f = COSTS["fee_bps_per_side"] / 1e4
    if direction == "long":
        return exit_ * (1 - s) / (entry * (1 + s)) - 1 - 2 * f
    return entry * (1 - s) / (exit_ * (1 + s)) - 1 - 2 * f


def replay(inputs, bars):
    """Fixed paper replay of the frozen inputs. Reads bars only from publication onward; the decision to
    enter depends on nothing after the fill bar."""
    c = inputs["call"]
    if not c["eligible"]:
        return {"outcome": "NOT_ELIGIBLE", "detail": {"reason": c["ineligible_reason"]}}
    pub = parse_iso(c["source_published_at_utc"]); start = pub + timedelta(seconds=RULES["latency_sec"])
    end = start + timedelta(seconds=c["horizon_sec"])
    i0 = bars.first_after(start)
    f5 = lambda dt: dt.replace(second=0, microsecond=0) - timedelta(minutes=dt.minute % 5)
    gap_ok = bars.complete(f5(start), f5(end))
    # matched benchmark: market entry at the open of the first bar after start, exit at the horizon
    bench = None
    if gap_ok and i0 < len(bars.t):
        jb = bisect.bisect_right(bars.ts, end.timestamp()) - 1
        if jb > i0:
            bench = apply_costs(c["direction"], bars.o[i0], bars.c[jb])
    if not gap_ok:
        return {"outcome": "UNRESOLVED_DATA_GAP", "bench": None, "detail": {"window": [iso(start), iso(end)]}}
    lo, hi, inv, d = c["entry_low"], c["entry_high"], c["invalidation"], c["direction"]
    fill_deadline = start + timedelta(seconds=min(c["horizon_sec"], RULES["max_entry_window_sec"]))
    fi = None
    for i in range(i0, len(bars.t)):
        if bars.t[i] > fill_deadline: break
        if bars.l[i] <= hi and bars.h[i] >= lo:
            fi = i; break
    if fi is None:
        # Intent-to-treat: following the idea meant no position (0%), while the benchmark still traded.
        # Dropping no-fills would keep only the ideas whose limit entry was reached, which flatters them.
        return {"outcome": "NO_FILL", "net": 0.0, "bench": bench, "excess": (0.0 - bench) if bench is not None else None,
                "detail": {"deadline": iso(fill_deadline)}}
    fill = min(bars.o[fi], hi) if d == "long" else max(bars.o[fi], lo)
    exit_i, exit_p, why = None, None, "HORIZON"
    for i in range(fi, len(bars.t)):
        if bars.t[i] > end: break
        if (d == "long" and bars.l[i] <= inv) or (d == "short" and bars.h[i] >= inv):
            gap_px = (min(bars.o[i], inv) if d == "long" else max(bars.o[i], inv)) if i > fi else inv
            exit_i, exit_p, why = i, gap_px, "INVALIDATION"; break
        exit_i, exit_p = i, bars.c[i]
    net = apply_costs(d, fill, exit_p)
    return {"outcome": "RESOLVED", "fill_at": iso(bars.t[fi]), "fill_price": round(fill, 4), "exit_at": iso(bars.t[exit_i]),
            "exit_price": round(exit_p, 4), "exit_reason": why, "net": net, "bench": bench,
            "excess": (net - bench) if bench is not None else None, "detail": {}}


def store_result(db, digest, r):
    db.execute("INSERT INTO psr_replay_result(inputs_sha256, outcome, fill_at_utc, fill_price, exit_at_utc, exit_price, exit_reason, net_return,"
               " bench_net_return, excess_return, detail) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
               (digest, r["outcome"], r.get("fill_at"), r.get("fill_price"), r.get("exit_at"), r.get("exit_price"), r.get("exit_reason"),
                r.get("net"), r.get("bench"), r.get("excess"), json.dumps(r.get("detail", {}))))


def source_record(rows, cluster_of, seed):
    """Eligible calls vs matched benchmark after costs, per operator cluster. Context for a human; never a
    ranking used for entries."""
    out = {}
    by = defaultdict(list)
    for r in rows: by[cluster_of[r["source_handle"]]].append(r)
    for cl, rs in by.items():
        elig = [r for r in rs if r["eligible"]]
        res = [r for r in elig if r["outcome"] in ("RESOLVED", "NO_FILL") and r["excess"] is not None]
        ex = [r["excess"] for r in res]
        ci = None
        if len(ex) >= 5:
            rnd = random.Random(seed); ms = []
            for _ in range(2000):
                s = [ex[rnd.randrange(len(ex))] for _ in ex]; ms.append(sum(s) / len(s))
            ms.sort(); ci = [ms[49], ms[1949]]
        mean = (sum(ex) / len(ex)) if ex else None
        if len(res) < RULES["verdict_min_resolved"]:
            verdict = "too few to judge (%d resolved; needs %d)" % (len(res), RULES["verdict_min_resolved"])
        elif ci and ci[0] > 0:
            verdict = "ahead of matched benchmark after costs in this sample"
        elif ci and ci[1] < 0:
            verdict = "behind matched benchmark after costs in this sample"
        else:
            verdict = "no measurable difference from matched benchmark"
        out[cl] = {"handles": sorted({r["source_handle"] for r in rs}), "calls": len(rs), "eligible": len(elig),
                   "resolved": len(res), "no_fill_scored_0": sum(r["outcome"] == "NO_FILL" for r in elig),
                   "data_gap": sum(r["outcome"] == "UNRESOLVED_DATA_GAP" for r in elig),
                   "coverage": round(len(res) / len(elig), 3) if elig else 0.0,
                   "mean_excess": mean, "ci95": ci, "verdict": verdict}
    return out


# ------------------------------------------------------------------------------------------ map
def build_map(bars, rows):
    """Per display time zone and regime: day-of-week x hour cells. Underlying hours and calls are fixed in UTC;
    the time zone only changes which cell an hour or call is drawn in."""
    hours = []
    t = WINDOW_START
    vols = []
    while t < WINDOW_END:
        a, b = t, t + timedelta(hours=1)
        i, j = bisect.bisect_right(bars.ts, a.timestamp()), bisect.bisect_right(bars.ts, b.timestamp())
        n = j - i
        v = sum(bars.v[i:j]); vols.append(v)
        hours.append({"t": t, "bars": n, "vol": v, "regime": bars.regime(t)})
        t = b
    q = sorted(x for x in vols if x > 0)
    t1, t2 = q[len(q) // 3], q[2 * len(q) // 3]
    for h in hours:
        h["liq"] = None if h["bars"] == 0 else ("low" if h["vol"] < t1 else ("mid" if h["vol"] < t2 else "high"))
    out = {}
    for tzn in DISPLAY_TZS:
        Z = ZoneInfo(tzn); out[tzn] = {}
        for reg in REGIMES:
            cells = defaultdict(lambda: {"hours": 0, "observed": 0, "usable": 0, "signals": 0, "eligible": 0, "resolved": 0,
                                         "ahead": 0, "excess_sum": 0.0, "liq": Counter(), "regimes": Counter(), "call_ids": [],
                                         "unresolved_gap": 0, "no_fill": 0})
            for h in hours:
                if reg != "all" and h["regime"] != reg: continue
                lt = h["t"].astimezone(Z); c = cells[(lt.weekday(), lt.hour)]
                c["hours"] += 1; c["observed"] += h["bars"] > 0; c["usable"] += h["bars"] >= RULES["usable_bars_per_hour"]
                if h["liq"]: c["liq"][h["liq"]] += 1
                c["regimes"][h["regime"]] += 1
            for r in rows:
                if reg != "all" and r["regime"] != reg: continue
                lt = parse_iso(r["published"]).astimezone(Z); c = cells[(lt.weekday(), lt.hour)]
                c["signals"] += 1; c["eligible"] += r["eligible"]; c["call_ids"].append(r["call_id"])
                if r["outcome"] in ("RESOLVED", "NO_FILL") and r["excess"] is not None:
                    c["resolved"] += 1; c["excess_sum"] += r["excess"]; c["ahead"] += r["excess"] > 0
                c["unresolved_gap"] += r["outcome"] == "UNRESOLVED_DATA_GAP"; c["no_fill"] += r["outcome"] == "NO_FILL"
            grid = []
            for (dw, hr), c in cells.items():
                grid.append({"d": dw, "h": hr, "hours": c["hours"], "observed": c["observed"], "usable": c["usable"],
                             "signals": c["signals"], "eligible": c["eligible"], "resolved": c["resolved"], "ahead": c["ahead"],
                             "mean_excess": (c["excess_sum"] / c["resolved"]) if c["resolved"] else None,
                             "sparse": c["resolved"] < RULES["sparse_below_resolved"],
                             "liq": c["liq"].most_common(1)[0][0] if c["liq"] else "none",
                             "regimes": dict(c["regimes"]), "call_ids": c["call_ids"], "gap": c["unresolved_gap"], "no_fill": c["no_fill"]})
            out[tzn][reg] = sorted(grid, key=lambda g: (g["d"], g["h"]))
    return out, len(hours)


# ------------------------------------------------------------------------------------------ page
DIV_NEG, DIV_MID, DIV_POS, SPARSE = "#8b6fd6", "#2a3140", "#2fb8a6", "#4a4f58"


def pct(x, nd=2):
    return "n/a" if x is None else ("%+.*f%%" % (nd, 100 * x))


def mention_svg(series, pub):
    W, H, L, R, T, B = 500, 230, 34, 10, 14, 30
    n = len(series); ymax = max(max(s["raw"] for s in series), 4) * 1.1
    X = lambda i: L + (W - L - R) * i / (n - 1); Y = lambda v: T + (H - T - B) * (1 - v / ymax)
    band = " ".join("%.1f,%.1f" % (X(i), Y(s["base_hi"])) for i, s in enumerate(series)) + " " + \
           " ".join("%.1f,%.1f" % (X(i), Y(s["base_lo"])) for i, s in reversed(list(enumerate(series))))
    line = lambda k: " ".join("%.1f,%.1f" % (X(i), Y(s[k])) for i, s in enumerate(series))
    pi = next(i for i, s in enumerate(series) if parse_iso(s["hour_utc"]) <= pub < parse_iso(s["hour_utc"]) + timedelta(hours=1))
    px = X(pi + (pub - parse_iso(series[pi]["hour_utc"])).total_seconds() / 3600)
    ticks = "".join('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" class="grid"/><text x="%d" y="%.1f" class="tick" text-anchor="end">%d</text>'
                    % (L, W - R, Y(v), Y(v), L - 5, Y(v) + 4, v) for v in range(0, int(ymax) + 1, 10))
    xt = "".join('<text x="%.1f" y="%d" class="tick" text-anchor="middle">%s</text>' % (X(i), H - 10, ("%+dh" % (i - pi)))
                 for i in range(0, n, 12))
    pts = "".join('<circle cx="%.1f" cy="%.1f" r="9" class="hit" data-i="%d"/>' % (X(i), Y(s["unique"]), i) for i, s in enumerate(series))
    return ('<svg viewBox="0 0 %d %d" class="chart" role="img" aria-label="Unique-source mentions per hour vs baseline">%s'
            '<polygon points="%s" class="band"/><polyline points="%s" class="raw"/><polyline points="%s" class="uniq"/>'
            '<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" class="pub"/><text x="%.1f" y="%d" class="publbl">published</text>%s%s</svg>'
            % (W, H, ticks, band, line("raw"), line("unique"), px, px, T, H - B, px + 4, T + 10, xt, pts))


def render_page(ctx):
    d = json.dumps(ctx["js"], separators=(",", ":"))
    s, rp, inp = ctx["sample"], ctx["sample_result"], ctx["sample_inputs"]
    sr = ctx["sample_record"]
    edit = ctx["sample_edit"]
    vel = ctx["velocity"]; at = next(v for v in vel if parse_iso(v["hour_utc"]) <= SAMPLE_PUBLISHED < parse_iso(v["hour_utc"]) + timedelta(hours=1))
    flags = "".join('<span class="flag">%s</span>' % html.escape(f) for f in s["flags"])
    inputs_view = html.escape(json.dumps({k: inp[k] for k in ("call", "costs", "benchmark", "data")}, indent=1, ensure_ascii=False))
    recrow = "<tr><td>%s</td><td>%d</td><td>%d</td><td>%d</td><td>%.0f%%</td><td>%s</td><td>%s</td></tr>" % (
        html.escape(", ".join(sr["handles"])), sr["calls"], sr["eligible"], sr["resolved"], 100 * sr["coverage"], pct(sr["mean_excess"]),
        "n/a" if not sr["ci95"] else "%s to %s" % (pct(sr["ci95"][0]), pct(sr["ci95"][1])))
    return PAGE.format(
        version=VERSION, data=d, window="%s &rarr; %s" % (iso(WINDOW_START), iso(WINDOW_END)),
        handle=html.escape(s["source_handle"]), published=s["source_published_at_utc"], captured=html.escape(ctx["captured_at"]),
        raw=html.escape(s["raw_text"]), flags=flags, edit_at=edit["source_edited_at_utc"], edit_text=html.escape(edit["edited_text"]),
        inst=s["instrument"], dirn=s["direction"], elo="%.2f" % s["entry_low"], ehi="%.2f" % s["entry_high"], inv="%.2f" % s["invalidation"],
        hz="%dh" % (s["horizon_sec"] // 3600), svg=mention_svg(vel, SAMPLE_PUBLISHED), vel_u=at["unique"], vel_b="%g" % at["baseline"],
        vel_r="%.1f" % at["ratio"], vel_raw=at["raw"], inputs=inputs_view, sha=ctx["sample_sha"],
        fill_at=rp["fill_at"], fill=rp["fill_price"], exit_at=rp["exit_at"], exit_p=rp["exit_price"], exit_why=rp["exit_reason"],
        net=pct(rp["net"]), bench=pct(rp["bench"]), excess=pct(rp["excess"]), recrow=recrow, verdict=html.escape(sr["verdict"]),
        deferred=", ".join(DEFERRED_ADAPTERS), substrate=ctx["substrate_link"], hours=ctx["window_hours"], ncalls=ctx["n_calls"],
        neligible=ctx["n_eligible"], nresolved=ctx["n_resolved"], featured=ctx["sample_call_id"],
        neg=DIV_NEG, mid=DIV_MID, pos=DIV_POS, sparse=SPARSE)


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Idea to map (prototype, synthetic)</title>
<style>
:root{{--bg:#07090f;--panel:#10141c;--line:#252b36;--ink:#e9ecf1;--dim:#97a0ae;--gold:#e8ba48;--goldbg:#3a2f12;--neg:{neg};--mid:{mid};--pos:{pos};--sparse:{sparse}}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",Inter,sans-serif}}
main{{max-width:560px;margin:0 auto;padding:12px 14px 60px}}
.banner{{position:sticky;top:0;z-index:5;background:#1b1408;border:1.5px solid var(--gold);color:var(--gold);border-radius:10px;padding:7px 10px;
  font-weight:700;font-size:13px;letter-spacing:.04em;text-align:center}}
.banner small{{display:block;color:#d9c79a;font-weight:500;letter-spacing:0;font-size:11.5px}}
h1{{font-size:24px;line-height:1.2;margin:18px 0 4px}} h2{{font-size:17px;margin:0 0 8px}} .sub{{color:var(--dim);font-size:13px}}
section{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:14px;margin:14px 0}}
.step{{color:var(--dim);font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;margin-bottom:4px}}
.quote{{font-size:18px;line-height:1.4;border-left:3px solid var(--gold);padding:6px 0 6px 12px;margin:8px 0}}
.kv{{display:grid;grid-template-columns:auto 1fr;gap:3px 12px;font-size:13.5px}} .kv b{{color:var(--dim);font-weight:500}}
.mono{{font-family:ui-monospace,"DejaVu Sans Mono",Menlo,monospace}}
.ts{{font-family:ui-monospace,"DejaVu Sans Mono",monospace;color:var(--gold);font-weight:700}}
.flag{{display:inline-block;font-size:11.5px;border:1px solid #6b5a2a;color:#f0d78f;border-radius:999px;padding:2px 8px;margin:3px 4px 0 0}}
.note{{font-size:12.5px;color:var(--dim);margin-top:8px}}
.chart{{width:100%;height:auto}} .grid{{stroke:#252b36;stroke-width:1}} .tick{{fill:#97a0ae;font-size:11px}}
.band{{fill:#2fb8a6;opacity:.14}} .raw{{fill:none;stroke:#8b93a3;stroke-width:1.5;stroke-dasharray:4 3}} .uniq{{fill:none;stroke:var(--pos);stroke-width:2}}
.pub{{stroke:var(--gold);stroke-width:2}} .publbl{{fill:var(--gold);font-size:11px;font-weight:700}} .hit{{fill:transparent}}
.legend{{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;color:var(--dim);margin-top:6px}} .sw{{display:inline-block;width:14px;height:3px;vertical-align:middle;margin-right:5px}}
pre{{white-space:pre-wrap;word-break:break-word;background:#0a0d13;border:1px solid var(--line);border-radius:10px;padding:10px;font-size:11.5px;max-height:260px;overflow:auto;margin:6px 0}}
.sha{{font-family:ui-monospace,monospace;font-size:12px;background:var(--goldbg);color:var(--gold);border-radius:8px;padding:6px 8px;word-break:break-all}}
table{{width:100%;border-collapse:collapse;font-size:12.5px}} td,th{{border-bottom:1px solid var(--line);padding:5px 4px;text-align:left}} th{{color:var(--dim);font-weight:500}}
.big{{font-size:22px;font-weight:800}} .row3{{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:8px 0}}
.tile{{background:#0a0d13;border:1px solid var(--line);border-radius:10px;padding:8px}} .tile b{{display:block;color:var(--dim);font-size:11.5px;font-weight:500}}
.seg{{display:flex;gap:4px;flex-wrap:wrap;margin:4px 0 8px}} .seg button{{background:#0a0d13;color:var(--ink);border:1px solid var(--line);border-radius:999px;padding:6px 11px;font-size:12.5px}}
.seg button.on{{background:var(--gold);color:#1c1505;border-color:var(--gold);font-weight:700}}
.window{{font-family:ui-monospace,monospace;font-size:11.5px;color:var(--dim)}}
.map{{display:grid;grid-template-columns:30px repeat(24,1fr);gap:2px;margin-top:6px}}
.map .lab{{font-size:10px;color:var(--dim);display:flex;align-items:center}} .map .hl{{font-size:9px;color:var(--dim);text-align:center}}
.cell{{aspect-ratio:1/1.35;border-radius:3px;cursor:pointer;position:relative}}
.cell.sparse{{background:repeating-linear-gradient(135deg,var(--sparse) 0 3px,#3a3e46 3px 6px)}}
.cell.none{{background:#151922}} .cell.gapped::after{{content:"";position:absolute;right:1px;top:1px;width:4px;height:4px;border-radius:50%;background:#e06b5f}}
.cell.sel{{outline:2.5px solid var(--gold);outline-offset:1px;z-index:2}} .cell.feat{{box-shadow:inset 0 0 0 2px var(--gold)}}
.scale{{display:flex;align-items:center;gap:6px;font-size:11.5px;color:var(--dim);margin-top:8px;flex-wrap:wrap}}
.grad{{width:120px;height:9px;border-radius:5px;background:linear-gradient(90deg,var(--neg),var(--mid),var(--pos))}}
.hatch{{width:16px;height:12px;border-radius:2px;background:repeating-linear-gradient(135deg,var(--sparse) 0 3px,#3a3e46 3px 6px)}}
#drill{{margin-top:12px}} #drill .miss li{{color:#f2b2aa}} .callrow{{border:1px solid var(--line);border-radius:10px;padding:8px;margin:6px 0;font-size:12.5px}}
.callrow.feat{{border-color:var(--gold);background:#17130a}} .tag{{font-size:10.5px;border-radius:5px;padding:1px 6px;margin-left:4px;background:#252b36;color:#cfd5de}}
#tip{{position:fixed;pointer-events:none;background:#000c;border:1px solid var(--line);border-radius:8px;padding:6px 8px;font-size:12px;display:none;z-index:9}}
details summary{{cursor:pointer;color:var(--dim);font-size:12.5px}}
</style></head><body><main>
<div class="banner">PROTOTYPE · SYNTHETIC DATA · PAPER REPLAY ONLY<small>Every call is a hypothesis for human review. Nothing here places, ranks or triggers a trade.</small></div>
<h1>Someone shares a trade idea.<br>What would it take to trust it?</h1>
<div class="sub">{version} · offline · test window (UTC, fixed) <span class="window">{window}</span></div>

<section id="s-setup"><div class="step">1 · Sample setup, captured</div>
<div class="kv"><b>source</b><span>{handle} <span class="tag">SYNTHETIC</span></span>
<b>published</b><span class="ts">{published}</span><b>captured</b><span class="mono">{captured}</span></div>
<div class="quote">{raw}</div><div>{flags}</div>
<div class="note">Edited at <span class="mono">{edit_at}</span>: “{edit_text}” The edit is kept and shown; the replay uses the version first published.</div></section>

<section id="s-normal"><div class="step">2 · Normalised (from the text only)</div>
<div class="kv mono"><b>instrument</b><span>{inst} <span class="tag">Solana sample</span></span><b>direction</b><span>{dirn}</span>
<b>entry</b><span>{elo} – {ehi}</span><b>invalidation</b><span>{inv}</span><b>horizon</b><span>{hz}</span></div>
<div class="note">Adapters for {deferred} are not built (future). Calls missing any field stay in the register as ineligible, with the reason.</div></section>

<section id="s-velocity"><div class="step">3 · Mention rate vs this instrument’s baseline</div>
{svg}
<div class="legend"><span><i class="sw" style="background:var(--pos)"></i>unique sources / hour</span><span><i class="sw" style="background:#8b93a3"></i>raw mentions (incl. reposts)</span>
<span><i class="sw" style="background:#2fb8a633;height:9px"></i>same-hour baseline, prior 7 days</span></div>
<div class="row3"><div class="tile"><b>unique sources</b><span class="big">{vel_u}</span></div><div class="tile"><b>baseline</b><span class="big">{vel_b}</span></div><div class="tile"><b>velocity</b><span class="big">{vel_r}×</span></div></div>
<div class="note">Hour of publication: {vel_raw} raw mentions collapse to {vel_u} unique sources after reposts are dropped and overlapping accounts are merged. Context only: a spike never opens a position.</div></section>

<section id="s-inputs"><div class="step">4 · Frozen replay inputs (immutable)</div>
<div class="sha">sha256 {sha}</div><pre>{inputs}</pre>
<div class="note">Stored in an append-only table: UPDATE and DELETE abort. The result row is bound to this hash.</div></section>

<section id="s-replay"><div class="step">5 · Paper replay vs matched benchmark, after costs</div>
<div class="kv mono"><b>filled</b><span>{fill} at {fill_at}</span><b>exit</b><span>{exit_p} at {exit_at} ({exit_why})</span></div>
<div class="row3"><div class="tile"><b>idea, net</b><span class="big">{net}</span></div><div class="tile"><b>benchmark, net</b><span class="big">{bench}</span></div><div class="tile"><b>difference</b><span class="big">{excess}</span></div></div>
<div class="note">One replay is one data point, not evidence of skill.</div></section>

<section id="s-record"><div class="step">6 · The source’s record so far</div>
<table><tr><th>handles</th><th>calls</th><th>eligible</th><th>scored</th><th>coverage</th><th>mean diff</th><th>95% interval</th></tr>{recrow}</table>
<div class="note"><b>Verdict:</b> {verdict}. Overlapping accounts count as one source. Not used to rank or trigger entries.</div></section>

<section id="s-map"><div class="step">7 · Strategy map: when do shared ideas hold up?</div>
<div class="sub">{ncalls} synthetic ideas · {neligible} eligible · {nresolved} scored · {hours} hours in the window</div>
<div class="seg" id="tzs"></div><div class="seg" id="regs"></div>
<div class="window" id="wnote"></div>
<div class="map" id="map"></div>
<div class="scale"><span>idea minus benchmark</span><span>−0.5%</span><span class="grad"></span><span>+0.5%</span><span class="hatch"></span><span>fewer than 3 scored</span><span style="color:#e06b5f">●</span><span>data gap</span></div>
<div id="drill"></div>
<details><summary>Table view of the selected cell</summary><pre id="tbl"></pre></details>
<div class="note">Substrate view (existing prototype, FIXTURE): {substrate}</div></section>
</main><div id="tip"></div>
<script>
const D={data};const FEAT={featured};let tz="UTC",reg="all",sel=null;
const days=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];
function col(v){{const lim=0.005;const t=Math.max(-1,Math.min(1,v/lim));const a=[0x2a,0x31,0x40],n=[0x8b,0x6f,0xd6],p=[0x2f,0xb8,0xa6];
 const b=t<0?n:p,k=Math.abs(t);return "rgb("+a.map((x,i)=>Math.round(x+(b[i]-x)*k)).join(",")+")"}}
function pct(x){{return x==null?"n/a":(x>=0?"+":"")+(100*x).toFixed(2)+"%"}}
function seg(id,opts,cur,fn){{const e=document.getElementById(id);e.innerHTML="";opts.forEach(o=>{{const b=document.createElement("button");b.textContent=o;if(o===cur)b.className="on";b.onclick=()=>fn(o);e.appendChild(b)}})}}
function draw(){{seg("tzs",D.tzs,tz,v=>{{tz=v;draw();if(sel)open_(sel.d,sel.h,true)}});seg("regs",D.regimes,reg,v=>{{reg=v;draw();if(sel)open_(sel.d,sel.h,true)}});
 document.getElementById("wnote").textContent="Displayed in "+tz+". Test window unchanged: "+D.window+" ("+D.hours+" h).";
 const m=document.getElementById("map");m.innerHTML='<div></div>'+Array.from({{length:24}},(_,h)=>'<div class="hl">'+(h%3?"":h)+'</div>').join("");
 const cells=D.map[tz][reg];const by={{}};cells.forEach(c=>by[c.d+"-"+c.h]=c);
 for(let d=0;d<7;d++){{m.insertAdjacentHTML("beforeend",'<div class="lab">'+days[d]+'</div>');
  for(let h=0;h<24;h++){{const c=by[d+"-"+h];const e=document.createElement("div");let cls="cell";
   if(!c||!c.hours){{cls+=" none"}}else if(c.sparse){{cls+=" sparse"}}else{{e.style.background=col(c.mean_excess)}}
   if(c&&c.hours-c.usable>0)cls+=" gapped";if(c&&c.call_ids.includes(FEAT))cls+=" feat";if(sel&&sel.d===d&&sel.h===h)cls+=" sel";
   e.className=cls;e.dataset.d=d;e.dataset.h=h;e.onclick=()=>open_(d,h);
   e.onmousemove=ev=>{{const t=document.getElementById("tip");t.style.display="block";t.style.left=(ev.clientX+12)+"px";t.style.top=(ev.clientY+12)+"px";
    t.innerHTML=c?(days[d]+" "+h+":00 "+tz+"<br>scored "+c.resolved+" · signals "+c.signals+"<br>"+(c.sparse?"too few to judge":"mean "+pct(c.mean_excess))):"no hours"}};
   e.onmouseleave=()=>document.getElementById("tip").style.display="none";m.appendChild(e)}}}}}}
function open_(d,h,keep){{sel={{d,h}};if(!keep)draw();const c=(D.map[tz][reg].find(x=>x.d===d&&x.h===h))||{{hours:0,observed:0,usable:0,signals:0,eligible:0,resolved:0,ahead:0,call_ids:[],gap:0,no_fill:0,liq:"none",regimes:{{}}}};
 const miss=[];if(c.hours-c.observed>0)miss.push((c.hours-c.observed)+" of "+c.hours+" hours have no price data");
 if(c.observed-c.usable>0)miss.push((c.observed-c.usable)+" observed hours are too incomplete to use");
 if(c.signals-c.eligible>0){{const k=c.signals-c.eligible;miss.push(k+(k>1?" ideas":" idea")+" left out: entry, invalidation, horizon or instrument not stated")}}
 if(c.gap>0)miss.push(c.gap+(c.gap>1?" ideas":" idea")+" unresolved: data gap during the replay");if(c.no_fill>0)miss.push(c.no_fill+(c.no_fill>1?" ideas":" idea")+" never reached the entry (scored as 0% vs benchmark)");
 if(c.resolved<D.sparse)miss.push("only "+c.resolved+" scored: fewer than "+D.sparse+", so no colour and no verdict");
 const calls=c.call_ids.map(i=>D.calls[i]).sort((a,b)=>(b.id===FEAT)-(a.id===FEAT)).slice(0,6).map(k=>'<div class="callrow'+(k.id===FEAT?" feat":"")+'"><span class="mono">'+k.pub+'</span> '+k.src+
  '<span class="tag">'+k.outcome+'</span>'+(k.id===FEAT?'<span class="tag" style="background:#e8ba48;color:#1c1505">sample</span>':'')+'<br>'+k.text+(k.excess!=null?'<br><span class="mono">vs benchmark '+pct(k.excess)+'</span>':'')+'</div>').join("");
 document.getElementById("drill").innerHTML='<h2>'+days[d]+' '+String(h).padStart(2,"0")+':00 · '+tz+' · '+reg+'</h2>'+
  '<div class="row3"><div class="tile"><b>hours observed</b><span class="big">'+c.observed+'/'+c.hours+'</span></div><div class="tile"><b>hours usable</b><span class="big">'+c.usable+'</span></div><div class="tile"><b>signals</b><span class="big">'+c.signals+'</span></div></div>'+
  '<div class="row3"><div class="tile"><b>scored paper outcomes</b><span class="big">'+c.resolved+'</span></div><div class="tile"><b>ahead of benchmark</b><span class="big">'+c.ahead+'/'+c.resolved+'</span></div><div class="tile"><b>liquidity</b><span class="big">'+c.liq+'</span></div></div>'+
  '<div class="note">regime hours: '+Object.entries(c.regimes).map(([k,v])=>k+" "+v).join(" · ")+'</div>'+
  '<h2 style="margin-top:10px">Where evidence is missing</h2><ul class="miss">'+(miss.length?miss.map(x=>"<li>"+x+"</li>").join(""):"<li style='color:#9fe0d6'>nothing missing in this cell</li>")+'</ul>'+
  '<h2>Hypotheses in this cell</h2>'+(calls||'<div class="note">none</div>');
 document.getElementById("tbl").textContent=JSON.stringify(Object.assign({{}},c,{{call_ids:c.call_ids.length+" ids"}}),null,1)}}
draw();const f=D.map.UTC.all.find(c=>c.call_ids.includes(FEAT));
</script></body></html>"""


# ------------------------------------------------------------------------------------------ demo
def demo(out, seed=20261207, substrate_html=None):
    os.makedirs(out, exist_ok=True)
    rnd = random.Random(seed)
    rows = make_prices(seed)
    csv_text = prices_csv(rows); bars_sha = sha256_text(csv_text)
    open(os.path.join(out, "SYNTHETIC_SOLUSDC_5m.csv"), "w", encoding="utf-8").write(csv_text)
    bars = Bars(rows)
    sources, cluster, calls = make_sources_and_calls(rnd, bars)
    mentions = make_mentions(random.Random(seed + 1), cluster)
    db = open_register(os.path.join(out, "register.sqlite"))
    db.executemany("INSERT INTO psr_mention(mention_id, instrument, account, source_cluster, mentioned_at_utc, repost_of) VALUES(?,?,?,?,?,?)", mentions)
    log = []
    say = lambda s: (log.append(s), print(s))
    say("IDEA_TO_MAP %s  (SYNTHETIC fixtures, seed %d, offline)" % (VERSION, seed))
    say("bars: %d five-minute SYNTHETIC SOL/USDC bars, sha256 %s" % (len(rows), bars_sha))
    ids = []
    for c in calls:
        cap = c["published"] + timedelta(minutes=7)
        ids.append((capture(db, c, cap, cluster), c))
    feat = next(i for i, c in ids if c.get("featured"))
    s = dict(zip(["call_id", "source_handle", "source_published_at_utc", "raw_text", "instrument", "direction", "entry_low", "entry_high", "invalidation",
                  "horizon_sec", "flags", "eligible"], db.execute("SELECT call_id, source_handle, source_published_at_utc, raw_text, instrument, direction,"
                  " entry_low, entry_high, invalidation, horizon_sec, flags, eligible FROM psr_call WHERE call_id=?", (feat,)).fetchone()))
    s["flags"] = json.loads(s["flags"])
    say("1 capture   %s published %s, captured %s" % (s["source_handle"], s["source_published_at_utc"], iso(SAMPLE_PUBLISHED + timedelta(minutes=7))))
    say("2 normalise %s %s entry %.2f-%.2f invalidation %.2f horizon %dh flags=%s" % (s["instrument"], s["direction"], s["entry_low"], s["entry_high"],
        s["invalidation"], s["horizon_sec"] // 3600, s["flags"]))
    vel = velocity(mentions, SAMPLE_PUBLISHED)
    at = next(v for v in vel if v["hour_utc"] == iso(SAMPLE_PUBLISHED.replace(minute=0, second=0)))
    say("3 velocity  %d raw -> %d unique sources vs baseline %g (%.1fx). Context only." % (at["raw"], at["unique"], at["baseline"], at["ratio"]))
    results = []
    frozen_at = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    for cid, c in ids:
        inputs, digest = freeze_inputs(db, cid, bars_sha, frozen_at)
        r = replay(inputs, bars); store_result(db, digest, r)
        results.append({"call_id": cid, "source_handle": "@" + c["source"], "published": iso(c["published"]), "eligible": inputs["call"]["eligible"],
                        "outcome": r["outcome"], "excess": r.get("excess"), "net": r.get("net"), "bench": r.get("bench"),
                        "regime": bars.regime(c["published"]), "text": c["text"], "sha": digest})
        if cid == feat:
            s_inputs, s_sha, s_res = inputs, digest, r
    db.commit()
    say("4 freeze    sample inputs sha256 %s" % s_sha)
    say("5 replay    %s fill %.2f exit %.2f (%s) net %s vs benchmark %s -> %s" % (s_res["outcome"], s_res["fill_price"], s_res["exit_price"],
        s_res["exit_reason"], pct(s_res["net"]), pct(s_res["bench"]), pct(s_res["excess"])))
    cluster_of = {"@" + k: v for k, v in cluster.items()}
    rec = source_record(results, cluster_of, seed)
    srec = rec[cluster["synthetic_A"]]
    say("6 record    %s: %d calls, %d eligible, %d scored, coverage %.0f%%, mean %s -> %s" % (", ".join(srec["handles"]), srec["calls"],
        srec["eligible"], srec["resolved"], 100 * srec["coverage"], pct(srec["mean_excess"]), srec["verdict"]))
    mp, nh = build_map(bars, results)
    fc = next(c for c in mp["UTC"]["all"] if feat in c["call_ids"])
    say("7 map       sample idea sits in UTC cell %s %02d:00: %d scored, %d/%d hours usable, sparse=%s" % (
        ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][fc["d"]], fc["h"], fc["resolved"], fc["usable"], fc["hours"], fc["sparse"]))
    edit = dict(zip(["source_edited_at_utc", "edited_text"], db.execute("SELECT source_edited_at_utc, edited_text FROM psr_call_edit WHERE call_id=?", (feat,)).fetchone()))
    js = {"tzs": DISPLAY_TZS, "regimes": REGIMES, "window": "%s to %s" % (iso(WINDOW_START), iso(WINDOW_END)), "hours": nh,
          "sparse": RULES["sparse_below_resolved"], "map": mp,
          "calls": {r["call_id"]: {"id": r["call_id"], "pub": r["published"], "src": html.escape(r["source_handle"]), "outcome": r["outcome"],
                                   "excess": r["excess"], "text": html.escape(r["text"])} for r in results}}
    ctx = {"js": js, "sample": s, "sample_result": s_res, "sample_inputs": s_inputs, "sample_sha": s_sha, "sample_record": srec,
           "sample_edit": edit, "velocity": vel, "captured_at": iso(SAMPLE_PUBLISHED + timedelta(minutes=7)),
           "substrate_link": ('<a href="%s" style="color:#e8ba48">open</a>' % html.escape(substrate_html)) if substrate_html else "run quickstart step 4",
           "window_hours": nh, "n_calls": len(results), "n_eligible": sum(r["eligible"] for r in results),
           "n_resolved": sum(r["outcome"] in ("RESOLVED", "NO_FILL") and r["excess"] is not None for r in results), "sample_call_id": feat}
    page = render_page(ctx)
    open(os.path.join(out, "idea_to_map.html"), "w", encoding="utf-8").write(page)
    summary = {"version": VERSION, "seed": seed, "bars_sha256": bars_sha, "sample_call_id": feat, "sample_inputs_sha256": s_sha,
               "sample": {k: s_res.get(k) for k in ("outcome", "fill_at", "fill_price", "exit_at", "exit_price", "exit_reason", "net", "bench", "excess")},
               "velocity_at_publication": at, "source_record": srec, "featured_cell_utc": {k: fc[k] for k in ("d", "h", "hours", "observed", "usable", "signals", "resolved", "sparse")},
               "counts": {"calls": len(results), "eligible": ctx["n_eligible"], "scored": ctx["n_resolved"],
                          "outcomes": dict(Counter(r["outcome"] for r in results))}, "log": log}
    json.dump(summary, open(os.path.join(out, "IDEA_TO_MAP_RESULT.json"), "w", encoding="utf-8"), indent=1, default=str)
    db.close()
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    d = sp.add_parser("demo"); d.add_argument("--out", required=True); d.add_argument("--seed", type=int, default=20261207)
    d.add_argument("--substrate-html")
    a = ap.parse_args(argv)
    demo(a.out, a.seed, a.substrate_html)
    return 0


if __name__ == "__main__":
    sys.exit(main())
