"""Substrate strategy-by-hour heatmap (PROTOTYPE R5, 6 Dec 2026). Read-only; one self-contained HTML page plus JSON.

    python3 -I substrate_heatmap.py --db SUBSTRATE.sqlite --html out.html --json out.json [--tz Australia/Melbourne]
                                    [--fresh-age-sec 60] [--min-resolved 5] [--label "..."]

Reads the real D57S1A table definitions (substrate_strategy_shadow_signals, substrate_price_marks, substrate_prices),
opened mode=ro. Four quantities are kept apart, by hour of day in the chosen time zone:
  observed  - minutes with any price mark for the asset, over the minutes that hour occurred in the window
  usable    - minutes with a FRESH mark no older than --fresh-age-sec, over the same minutes
  signals   - strategy signals fired in that hour (with how many fired on unusable or unobserved minutes)
  resolved  - resolved signals: wins / losses / flats, mean net return, win rate with a 95% Wilson interval
Regime and liquidity are derived per signal and shown in every cell:
  regime    - from the signal's own evidence: long_momentum_pct > +0.5 trend up, < -0.5 trend down, else range;
              volatility_pct > 1.0 adds "high vol". (Prototype thresholds, stated on the page.)
  liquidity - the asset's latest substrate_prices.volume_24h at or before the signal, in thirds of that asset's values
              across the window (low / mid / high, relative).
Cells with fewer than --min-resolved resolved signals get no outcome colour and say "too few to judge".
"""
from __future__ import annotations

import argparse, bisect, html, json, math, sqlite3, sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

VERSION = "SUBSTRATE_HEATMAP_PROTOTYPE_R5_20261206"
SEQ = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced", "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]


def wilson(w, n, z=1.96):
    if not n:
        return None
    p = w / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]


def regime(ev):
    try:
        e = json.loads(ev or "{}")
    except ValueError:
        return "unknown"
    m, v = e.get("long_momentum_pct"), e.get("volatility_pct")
    if m is None:
        return "unknown"
    r = "trend up" if m > 0.5 else ("trend down" if m < -0.5 else "range")
    return r + (" · high vol" if (v or 0) > 1.0 else "")


def compute(db, tz="Australia/Melbourne", fresh_age=60.0, min_resolved=5, start=None, end=None):
    Z = ZoneInfo(tz)
    c = sqlite3.connect("file:%s?mode=ro" % db, uri=True); c.row_factory = sqlite3.Row
    sigs = [dict(r) for r in c.execute("SELECT * FROM substrate_strategy_shadow_signals ORDER BY signal_at")]
    marks = c.execute("SELECT asset, observed_ts, source_ts, status FROM substrate_price_marks WHERE observed_ts IS NOT NULL").fetchall()
    prices = c.execute("SELECT symbol, fetched_at, volume_24h FROM substrate_prices ORDER BY fetched_at").fetchall()
    label = None
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='fixture_label'").fetchone():
        label = c.execute("SELECT note FROM fixture_label").fetchone()[0]
    ts_all = [s["signal_at"] for s in sigs] + [m["observed_ts"] for m in marks]
    if not ts_all:
        raise SystemExit("no signals and no price marks in this database")
    t0 = start or min(ts_all); t1 = end or max(ts_all) + 1
    t0 = math.floor(t0 / 60) * 60; t1 = math.ceil(t1 / 60) * 60
    possible = Counter()                     # minutes each local hour occurred in the window
    for m in range(int(t0), int(t1), 60):
        possible[datetime.fromtimestamp(m, Z).hour] += 1
    obs_min, use_min = defaultdict(set), defaultdict(set)
    for r in marks:
        minute = int(r["observed_ts"] // 60)
        obs_min[r["asset"]].add(minute)
        if str(r["status"]).upper() in ("FRESH", "OK") and r["source_ts"] is not None and r["observed_ts"] - r["source_ts"] <= fresh_age:
            use_min[r["asset"]].add(minute)
    assets = sorted(set(obs_min) | {s["asset_symbol"] for s in sigs})
    feed = {}
    for a in assets:
        ob, us = Counter(), Counter()
        for m in obs_min[a]:
            ob[datetime.fromtimestamp(m * 60, Z).hour] += 1
        for m in use_min[a]:
            us[datetime.fromtimestamp(m * 60, Z).hour] += 1
        feed[a] = [{"hour": h, "possible_min": possible[h], "observed_min": ob[h], "usable_min": us[h],
                    "observed_pct": round(100 * ob[h] / possible[h], 1) if possible[h] else None,
                    "usable_pct": round(100 * us[h] / possible[h], 1) if possible[h] else None,
                    "usable_of_observed_pct": round(100 * us[h] / ob[h], 1) if ob[h] else None} for h in range(24)]
    vol = defaultdict(list)
    for p in prices:
        vol[p["symbol"]].append((p["fetched_at"], p["volume_24h"]))
    def liq_value(sym, ts):
        arr = vol.get(sym) or []
        i = bisect.bisect_right([x[0] for x in arr], ts) - 1
        return arr[i][1] if i >= 0 else None
    vals = defaultdict(list)
    for s in sigs:
        s["_liq"] = liq_value(s["asset_symbol"], s["signal_at"])
        if s["_liq"] is not None:
            vals[s["asset_symbol"]].append(s["_liq"])
    cuts = {a: (sorted(v)[len(v) // 3], sorted(v)[2 * len(v) // 3]) for a, v in vals.items() if len(v) >= 3}
    def liq_bucket(s):
        if s["_liq"] is None or s["asset_symbol"] not in cuts:
            return "unknown"
        lo, hi = cuts[s["asset_symbol"]]
        return "low" if s["_liq"] < lo else ("high" if s["_liq"] >= hi else "mid")
    strategies = sorted({s["strategy_name"] for s in sigs})
    rows = {}
    for st in strategies:
        cells = []
        mine = [s for s in sigs if s["strategy_name"] == st]
        for h in range(24):
            hs = [s for s in mine if datetime.fromtimestamp(s["signal_at"], Z).hour == h]
            res = [s for s in hs if str(s["status"]).upper() == "RESOLVED" and s["net_return_pct"] is not None]
            w = sum(1 for s in res if s["outcome"] == "WIN"); l = sum(1 for s in res if s["outcome"] == "LOSS")
            unusable = sum(1 for s in hs if int(s["signal_at"] // 60) not in use_min[s["asset_symbol"]])
            unobserved = sum(1 for s in hs if int(s["signal_at"] // 60) not in obs_min[s["asset_symbol"]])
            cells.append({"hour": h, "signals": len(hs), "signals_on_unusable_minute": unusable, "signals_on_unobserved_minute": unobserved,
                          "open": len(hs) - len(res), "resolved": len(res), "wins": w, "losses": l, "flats": len(res) - w - l,
                          "mean_net_pct": round(sum(s["net_return_pct"] for s in res) / len(res), 3) if res else None,
                          "win_rate": round(w / len(res), 3) if res else None, "win_rate_ci95": wilson(w, len(res)),
                          "judgeable": len(res) >= min_resolved,
                          "regimes": dict(Counter(regime(s["evidence_json"]) for s in hs)),
                          "liquidity": dict(Counter(liq_bucket(s) for s in hs)),
                          "assets": sorted({s["asset_symbol"] for s in hs})})
        rows[st] = {"family": mine[0]["family"] if mine else "", "assets": sorted({s["asset_symbol"] for s in mine}), "cells": cells,
                    "totals": {"signals": len(mine), "resolved": sum(x["resolved"] for x in cells), "open": sum(x["open"] for x in cells)}}
    return {"version": VERSION, "db_label": label, "tz": tz, "window": [datetime.fromtimestamp(t0, Z).isoformat(), datetime.fromtimestamp(t1, Z).isoformat()],
            "fresh_age_sec": fresh_age, "min_resolved": min_resolved, "assets": assets, "feed": feed, "strategies": rows,
            "rules": {"regime": "long_momentum_pct > +0.5 trend up, < -0.5 trend down, else range; volatility_pct > 1.0 adds high vol",
                      "liquidity": "latest volume_24h at or before the signal, in thirds of that asset's values in the window (relative)"}}


def seq_color(v, vmax):
    if v is None or vmax <= 0:
        return None
    return SEQ[min(len(SEQ) - 1, int(round((len(SEQ) - 1) * v / vmax)))]


def div_color(v, lim):
    """Blue (gain) <-> grey midpoint <-> red (loss), linear in sRGB from the #efefef midpoint."""
    if v is None:
        return None
    t = max(-1.0, min(1.0, v / lim)) if lim else 0.0
    mid, pos, neg = (0xef, 0xef, 0xef), (0x1b, 0x64, 0xbe), (0xc6, 0x2f, 0x30)
    pole = pos if t >= 0 else neg; a = abs(t)
    return "#%02x%02x%02x" % tuple(round(m + (p - m) * a) for m, p in zip(mid, pole))


def ink(bg):
    if not bg:
        return "var(--text-primary)"
    r, g, b = (int(bg[i:i + 2], 16) / 255 for i in (1, 3, 5))
    lum = 0.2126 * r ** 2.2 + 0.7152 * g ** 2.2 + 0.0722 * b ** 2.2
    return "#191919" if lum > 0.28 else "#ffffff"


def render(d) -> str:
    E = html.escape
    hours = list(range(24))
    head = "".join('<th scope="col">%02d</th>' % h for h in hours)
    out = []
    banner = ('<p class="banner fixture">%s</p>' % E(d["db_label"])) if d["db_label"] else '<p class="banner">Data: %s</p>' % E("database rows as stored")
    def cell(text, bg, tip, cls=""):
        st = (' style="background:%s;color:%s"' % (bg, ink(bg))) if bg else ""
        return '<td class="%s"%s data-tip="%s">%s</td>' % (cls, st, E(tip, quote=True), text)
    # feed layers (per asset)
    feed_rows = {"observed": [], "usable": []}
    for a in d["assets"]:
        for layer in ("observed", "usable"):
            tds = []
            for x in d["feed"][a]:
                v = x["%s_pct" % layer]
                tip = "%s %02d:00 · observed %d of %d min · usable %d min (%s of observed)" % (
                    a, x["hour"], x["observed_min"], x["possible_min"], x["usable_min"],
                    "-" if x["usable_of_observed_pct"] is None else "%s%%" % x["usable_of_observed_pct"])
                if x["observed_min"] == 0:
                    tds.append(cell("not<br>observed", None, tip, "gap"))
                else:
                    tds.append(cell("%d%%" % round(v), seq_color(v, 100), tip))
            feed_rows[layer].append('<tr><th scope="row">%s</th>%s</tr>' % (E(a), "".join(tds)))
    smax = max([c["signals"] for r in d["strategies"].values() for c in r["cells"]] + [1])
    lim = max([abs(c["mean_net_pct"]) for r in d["strategies"].values() for c in r["cells"] if c["judgeable"] and c["mean_net_pct"] is not None] + [0.5])
    sig_rows, res_rows = [], []
    for st, r in d["strategies"].items():
        s_tds, r_tds = [], []
        for c in r["cells"]:
            reg = ", ".join("%s %d" % kv for kv in sorted(c["regimes"].items())) or "-"
            liq = ", ".join("%s %d" % kv for kv in sorted(c["liquidity"].items())) or "-"
            base = "%s %02d:00 · n=%d signals, %d resolved, %d open · regime: %s · liquidity: %s" % (st, c["hour"], c["signals"], c["resolved"], c["open"], reg, liq)
            flag = ""
            if c["signals_on_unusable_minute"]:
                flag = '<span class="flag">%d stale</span>' % c["signals_on_unusable_minute"]
            if c["signals"] == 0:
                s_tds.append(cell("0", None, base, "zero"))
            else:
                s_tds.append(cell("%d%s" % (c["signals"], ("<br>" + flag) if flag else ""), seq_color(c["signals"], smax), base + (" · %d fired on stale or absent data" % c["signals_on_unusable_minute"] if flag else "")))
            if c["resolved"] == 0:
                r_tds.append(cell("-" if c["signals"] == 0 else "%d open" % c["open"], None, base, "zero"))
            elif not c["judgeable"]:
                r_tds.append(cell("n=%d<br>too few" % c["resolved"], None, base + " · fewer than %d resolved: not judged" % d["min_resolved"], "few"))
            else:
                ci = c["win_rate_ci95"]
                txt = "%+.2f%%<br>n=%d" % (c["mean_net_pct"], c["resolved"])
                tip = base + " · W/L/F %d/%d/%d · mean net %+.2f%% · win rate %.0f%% (95%% CI %.0f-%.0f%%)" % (
                    c["wins"], c["losses"], c["flats"], c["mean_net_pct"], 100 * c["win_rate"], 100 * ci[0], 100 * ci[1])
                r_tds.append(cell(txt, div_color(c["mean_net_pct"], lim), tip))
        lab = '<th scope="row">%s<small>%s · %s · %d signals, %d resolved</small></th>' % (E(st), E(r["family"]), E("/".join(r["assets"])), r["totals"]["signals"], r["totals"]["resolved"])
        sig_rows.append("<tr>%s%s</tr>" % (lab, "".join(s_tds)))
        res_rows.append("<tr>%s%s</tr>" % (lab, "".join(r_tds)))
    def table(title, sub, rows):
        return ('<section><h2>%s</h2><p class="sub">%s</p><div class="scroll"><table><thead><tr><th scope="col">%s</th>%s</tr></thead>'
                '<tbody>%s</tbody></table></div></section>') % (E(title), sub, E("hour (%s)" % d["tz"]), head, "".join(rows))
    sections = [
        table("1 · Observation time", "Share of each hour's minutes with any price mark for the asset. <b>not observed</b> means the feed recorded nothing: it is not a zero.", feed_rows["observed"]),
        table("2 · Usable coverage", "Share of each hour's minutes with a FRESH mark no older than %ds. Observed but stale minutes count as observed, not usable." % d["fresh_age_sec"], feed_rows["usable"]),
        table("3 · Signals", "Signals fired, by strategy. <b>N stale</b>: N of them fired on a minute with no usable (fresh) mark for their asset, including minutes with no mark at all.", sig_rows),
        table("4 · Resolved outcomes", "Mean net return of resolved signals (blue gain, red loss, grey near zero) with n. Fewer than %d resolved: shown as <b>too few</b>, not coloured. Open signals are not outcomes." % d["min_resolved"], res_rows),
    ]
    page = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Substrate · strategy by hour</title><style>
.viz-root{color-scheme:light;--surface-1:#ffffff;--text-primary:#191919;--text-secondary:#666666;--grid:#e3e3e3;--gap:#f6f6f6;--flag:#8a4b00}
@media (prefers-color-scheme:dark){.viz-root{color-scheme:dark;--surface-1:#191919;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#333;--gap:#232323;--flag:#fbb315}}
*{box-sizing:border-box}body{margin:0;background:#ffffff}@media (prefers-color-scheme:dark){body{background:#191919}}
.viz-root{font:14px/1.4 system-ui,-apple-system,Segoe UI,sans-serif;color:var(--text-primary);background:var(--surface-1);padding:20px;max-width:1400px;margin:0 auto}
h1{font-size:20px;margin:0 0 4px}h2{font-size:15px;margin:24px 0 2px}.sub,.meta{color:var(--text-secondary);margin:0 0 8px;font-size:13px}
.banner{display:inline-block;margin:8px 0;padding:4px 10px;border:1px solid var(--grid);border-radius:4px;font-size:12px}
.banner.fixture{border-color:#fbb315;font-weight:600}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
table{border-collapse:separate;border-spacing:2px;font-variant-numeric:tabular-nums}
th{font-weight:500;color:var(--text-secondary);font-size:11px;text-align:center}
th[scope=row]{text-align:left;color:var(--text-primary);font-size:12px;padding-right:8px;max-width:150px;min-width:110px;word-break:break-word;position:sticky;left:0;background:var(--surface-1);z-index:1}
th[scope=row] small{display:block;color:var(--text-secondary);font-size:10px}
td{min-width:44px;width:44px;height:40px;text-align:center;font-size:11px;border-radius:4px;background:var(--gap);cursor:default}
td.gap{background:repeating-linear-gradient(45deg,var(--gap),var(--gap) 4px,var(--grid) 4px,var(--grid) 6px);color:var(--text-secondary);font-size:9px}
td.few{background:repeating-linear-gradient(135deg,var(--gap),var(--gap) 4px,var(--grid) 4px,var(--grid) 6px);color:var(--text-secondary);font-size:10px}
td.zero{color:var(--text-secondary)}
.flag{display:block;font-size:9px;font-weight:600;color:var(--flag);background:var(--surface-1);border-radius:3px;padding:0 2px;margin-top:2px}
#tip{position:fixed;pointer-events:none;max-width:320px;font:12px/1.4 system-ui,-apple-system,Segoe UI,sans-serif;background:var(--text-primary);color:var(--surface-1);padding:6px 8px;border-radius:4px;font-size:12px;display:none;z-index:9}
.legend{display:flex;flex-wrap:wrap;gap:16px;font-size:12px;color:var(--text-secondary);margin:6px 0}
.legend span.sw{display:inline-block;width:14px;height:14px;border-radius:3px;vertical-align:-3px;margin-right:4px}
ul.gaps{color:var(--text-secondary);font-size:13px;padding-left:18px}
</style></head><body><div class="viz-root">
<h1>Substrate · strategy by hour of day</h1>
<p class="meta">Window %(w0)s to %(w1)s · hours in %(tz)s · %(nsig)d signals, %(nres)d resolved, %(nopen)d open · %(ver)s</p>
%(banner)s
<div class="legend"><span><span class="sw" style="background:#cce3fd"></span><span class="sw" style="background:#2370cd"></span><span class="sw" style="background:#0e3d7e"></span>more (layers 1-3)</span>
<span><span class="sw" style="background:#c62f30"></span>loss · <span class="sw" style="background:#efefef"></span>near zero · <span class="sw" style="background:#1b64be"></span>gain (layer 4)</span>
<span><span class="sw" style="background:repeating-linear-gradient(45deg,#f6f6f6,#f6f6f6 3px,#bbb 3px,#bbb 5px)"></span>not observed</span>
<span><span class="sw" style="background:repeating-linear-gradient(135deg,#f6f6f6,#f6f6f6 3px,#bbb 3px,#bbb 5px)"></span>too few to judge</span></div>
%(sections)s
<h2>How regime and liquidity are derived</h2>
<ul class="gaps"><li>Regime: %(rr)s. Prototype thresholds; shown per cell on hover.</li><li>Liquidity: %(lr)s.</li>
<li>Every cell shows its own sample size; hover for wins, losses, flats, the 95%% interval, regime mix and liquidity mix.</li></ul>
<h2>Gaps</h2><ul class="gaps">%(gaps)s</ul>
<div id="tip" role="tooltip"></div></div><script>
(function(){var t=document.getElementById('tip');document.querySelectorAll('td[data-tip]').forEach(function(c){
c.addEventListener('mouseenter',function(){t.textContent=c.getAttribute('data-tip');t.style.display='block'});
c.addEventListener('mousemove',function(e){var x=Math.min(e.clientX+12,window.innerWidth-330);t.style.left=x+'px';t.style.top=(e.clientY+14)+'px'});
c.addEventListener('mouseleave',function(){t.style.display='none'});c.setAttribute('aria-label',c.getAttribute('data-tip'))});})();
</script></body></html>"""
    tot = d["strategies"].values()
    gaps = d.get("gaps") or []
    return page % {"w0": E(d["window"][0][:16]), "w1": E(d["window"][1][:16]), "tz": E(d["tz"]), "ver": E(d["version"]), "banner": banner,
                   "nsig": sum(r["totals"]["signals"] for r in tot), "nres": sum(r["totals"]["resolved"] for r in tot), "nopen": sum(r["totals"]["open"] for r in tot),
                   "sections": "".join(sections), "rr": E(d["rules"]["regime"]), "lr": E(d["rules"]["liquidity"]),
                   "gaps": "".join("<li>%s</li>" % E(g) for g in gaps) or "<li>none recorded</li>"}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True); ap.add_argument("--html", required=True); ap.add_argument("--json")
    ap.add_argument("--tz", default="Australia/Melbourne"); ap.add_argument("--fresh-age-sec", type=float, default=60.0)
    ap.add_argument("--min-resolved", type=int, default=5); ap.add_argument("--gap", action="append", default=[])
    a = ap.parse_args(argv)
    d = compute(a.db, a.tz, a.fresh_age_sec, a.min_resolved)
    d["gaps"] = list(a.gap)
    open(a.html, "w", encoding="utf-8").write(render(d))
    if a.json:
        json.dump(d, open(a.json, "w", encoding="utf-8"), indent=1)
    print(json.dumps({"html": a.html, "strategies": len(d["strategies"]), "assets": d["assets"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
