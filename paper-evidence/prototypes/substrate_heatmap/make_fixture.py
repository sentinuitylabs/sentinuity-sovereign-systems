"""Synthetic Substrate fixture DB using the real D57S1A table definitions (E2). FIXTURE, not market data.

    python3 -I make_fixture.py OUT.sqlite TRUTH.json

Deterministic (seed 7). Twenty-eight days ending 2026-12-06 00:00 AEDT, three strategies, two assets. Built-in edge cases:
  * 03:00-04:59 AEDT never observed (feed down)            -> "not observed", never "0 signals"
  * 14:00 AEDT observed but every mark stale               -> observed, 0% usable
  * dual_ma_trend_v1 fires at 14:00 on stale data          -> signals on unusable coverage are flagged
  * the last 6 signals are still OPEN                      -> signals > resolved
  * hours with 1-4 resolved signals                        -> "too few to judge"
"""
import json, math, os, random, sqlite3, sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

OUT, TRUTH = sys.argv[1], sys.argv[2]
MEL = ZoneInfo("Australia/Melbourne")
DDL = """
CREATE TABLE substrate_strategy_shadow_signals(
  signal_id INTEGER PRIMARY KEY AUTOINCREMENT, round_id INTEGER NOT NULL, strategy_name TEXT NOT NULL, family TEXT NOT NULL,
  asset_symbol TEXT NOT NULL, signal_type TEXT NOT NULL, signal_strength REAL NOT NULL, signal_at REAL NOT NULL,
  horizon_sec INTEGER NOT NULL, entry_price REAL NOT NULL, entry_source TEXT, entry_source_ts REAL, entry_status TEXT,
  estimated_cost_pct REAL NOT NULL, reason TEXT NOT NULL, evidence_json TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'OPEN',
  resolved_at REAL, exit_price REAL, exit_source TEXT, gross_return_pct REAL, net_return_pct REAL, outcome TEXT,
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE substrate_price_marks( id INTEGER PRIMARY KEY AUTOINCREMENT, asset TEXT, chain TEXT, quote_currency TEXT DEFAULT 'USD',
  price REAL, source TEXT, source_ts REAL, observed_ts REAL, status TEXT, confidence REAL, error TEXT, created_at REAL);
CREATE TABLE substrate_prices ( id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL, price_usd REAL NOT NULL,
  change_24h REAL DEFAULT 0, volume_24h REAL DEFAULT 0, high_24h REAL DEFAULT 0, low_24h REAL DEFAULT 0, rsi_14 REAL DEFAULT 50,
  bb_upper REAL DEFAULT 0, bb_lower REAL DEFAULT 0, bb_width REAL DEFAULT 0, fetched_at REAL NOT NULL);
CREATE TABLE fixture_label(note TEXT);
"""
rnd = random.Random(7)
if os.path.exists(OUT):
    os.remove(OUT)
c = sqlite3.connect(OUT); c.executescript(DDL)
c.execute("INSERT INTO fixture_label VALUES('SYNTHETIC FIXTURE: not market data. Made by make_fixture.py, seed 7.')")
end = datetime(2026, 12, 6, 0, 0, tzinfo=MEL); start = end - timedelta(days=28)
assets = {"BTC": 43500.0, "SOL": 210.0}
DEAD_HOURS, STALE_HOURS = {3, 4}, {14}
price = dict(assets)
t = start
while t < end:
    h = t.astimezone(MEL).hour
    for a in assets:
        price[a] *= math.exp(rnd.gauss(0, 0.0009))
        if h in DEAD_HOURS:
            continue
        if rnd.random() < 0.08:          # ordinary gaps: about 8% of minutes have no mark at all
            continue
        ts = t.timestamp()
        stale = h in STALE_HOURS or rnd.random() < 0.05
        src_ts = ts - (rnd.uniform(400, 900) if stale else rnd.uniform(0.2, 8.0))
        c.execute("INSERT INTO substrate_price_marks(asset, chain, price, source, source_ts, observed_ts, status, confidence, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                  (a, "solana" if a == "SOL" else "bitcoin", price[a], "fixture-feed", src_ts, ts, "STALE" if stale else "FRESH", 0.9, ts))
    if t.minute == 0:
        for a in assets:
            vol = (5e8 if a == "SOL" else 2e10) * (0.4 + 1.2 * (0.5 + 0.5 * math.sin((h - 9) / 24 * 2 * math.pi)))
            c.execute("INSERT INTO substrate_prices(symbol, price_usd, change_24h, volume_24h, fetched_at) VALUES(?,?,?,?,?)",
                      (a, price[a], rnd.gauss(0, 2), vol * rnd.uniform(0.85, 1.15), t.timestamp()))
    t += timedelta(minutes=1)

strategies = [("volatility_breakout_v1", "breakout", "BTC", {9, 10, 11, 21, 22}),
              ("dual_ma_trend_v1", "trend", "SOL", {13, 14, 15, 16, 20}),
              ("mean_reversion_z_v1", "mean_reversion", "BTC", {1, 2, 6, 7, 12})]
sigs = []
day = start
while day < end:
    for name, fam, asset, hours in strategies:
        for h in sorted(hours):
            if rnd.random() < 0.55:
                local = day.astimezone(MEL).replace(hour=h, minute=rnd.randint(0, 59), second=0)
                sigs.append((local.timestamp(), name, fam, asset))
    day += timedelta(days=1)
sigs.sort()
# one feed-down signal: a strategy firing inside the never-observed window must still be counted as a signal
sigs.append(((start + timedelta(days=2)).astimezone(MEL).replace(hour=3, minute=30).timestamp(), "mean_reversion_z_v1", "mean_reversion", "BTC"))
sigs.sort()
open_tail = 6
for i, (ts, name, fam, asset) in enumerate(sigs):
    mom = rnd.gauss(0, 0.9); vol = abs(rnd.gauss(0.6, 0.35))
    ev = {"long_momentum_pct": round(mom, 4), "volatility_pct": round(vol, 4), "samples": 36, "status": "FIXTURE"}
    resolved = i < len(sigs) - open_tail
    edge = {"breakout": 0.15, "trend": -0.1, "mean_reversion": 0.05}[fam]
    net = round(rnd.gauss(edge, 1.2) - 0.35, 4) if resolved else None
    out = None if net is None else ("WIN" if net > 0.05 else ("LOSS" if net < -0.05 else "FLAT"))
    c.execute("INSERT INTO substrate_strategy_shadow_signals(round_id, strategy_name, family, asset_symbol, signal_type, signal_strength, signal_at, horizon_sec, entry_price, entry_source, entry_source_ts, entry_status, estimated_cost_pct, reason, evidence_json, status, resolved_at, exit_price, exit_source, gross_return_pct, net_return_pct, outcome, created_at, updated_at) VALUES(1,?,?,?,?,?,?,900,?,?,?,?,0.35,'fixture',?,?,?,?,?,?,?,?,?,?)",
              (name, fam, asset, "LONG", round(rnd.uniform(0.3, 1), 3), ts, 100.0, "fixture-feed", ts, "FRESH", json.dumps(ev),
               "RESOLVED" if resolved else "OPEN", ts + 900 if resolved else None, 100.0 * (1 + (net or 0) / 100) if resolved else None,
               "fixture-feed" if resolved else None, None if net is None else net + 0.35, net, out, ts, ts))
c.commit()
truth = {"window_start": start.isoformat(), "window_end": end.isoformat(), "days": 28, "dead_hours": sorted(DEAD_HOURS), "stale_hours": sorted(STALE_HOURS),
         "signals": len(sigs), "open_signals": open_tail, "strategies": [s[0] for s in strategies], "assets": sorted(assets),
         "feed_down_signal_hour": 3}
json.dump(truth, open(TRUTH, "w"), indent=1)
print(json.dumps(truth))
