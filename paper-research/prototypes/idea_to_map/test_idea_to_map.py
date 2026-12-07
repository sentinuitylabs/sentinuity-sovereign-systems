#!/usr/bin/env python3
"""Tests for the idea-to-map prototype. Offline, standard library only.

    python -I prototypes/idea_to_map/test_idea_to_map.py
Prints one PASS/FAIL line per check and 'IDEA_TO_MAP_TESTS PASS n/n'. Exit 0 only if all pass.
"""
from __future__ import annotations
import json, os, sqlite3, subprocess, sys, tempfile
from datetime import timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import idea_to_map as m  # noqa: E402

R = []


def check(name, ok, detail=""):
    R.append(bool(ok)); print("%s  %s%s" % ("PASS" if ok else "FAIL", name, ("  (%s)" % detail) if detail else ""))


def main():
    tmp = tempfile.mkdtemp(prefix="idea_to_map_test_")
    a, b = os.path.join(tmp, "a"), os.path.join(tmp, "b")
    # offline: run the whole demo in a child whose socket module refuses to connect
    guard = ("import socket,sys\n"
             "def _no(*a,**k): raise OSError('network disabled for test')\n"
             "socket.socket.connect=_no; socket.create_connection=_no; socket.getaddrinfo=_no\n"
             "sys.argv=['idea_to_map.py','demo','--out',%r]\n"
             "sys.path.insert(0,%r)\nimport runpy; runpy.run_path(%r, run_name='__main__')\n") % (a, HERE, os.path.join(HERE, "idea_to_map.py"))
    p = subprocess.run([sys.executable, "-I", "-c", guard], capture_output=True, text=True, timeout=600)
    check("demo runs with networking disabled", p.returncode == 0, "rc=%d" % p.returncode)
    if p.returncode != 0:
        print(p.stdout[-800:], p.stderr[-800:]); return finish()
    m.demo(b)
    ra, rb = (json.load(open(os.path.join(x, "IDEA_TO_MAP_RESULT.json"), encoding="utf-8")) for x in (a, b))
    check("deterministic: same seed -> same bars, inputs hash and result", ra["bars_sha256"] == rb["bars_sha256"]
          and ra["sample_inputs_sha256"] == rb["sample_inputs_sha256"] and ra["sample"] == rb["sample"], ra["sample_inputs_sha256"][:16])

    db = sqlite3.connect(os.path.join(a, "register.sqlite"))
    for sql, nm in (("UPDATE psr_replay_input SET inputs_json='{}' WHERE input_id=1", "UPDATE inputs"),
                    ("DELETE FROM psr_replay_input WHERE input_id=1", "DELETE inputs"),
                    ("UPDATE psr_replay_result SET excess_return=1.0", "UPDATE results")):
        try:
            db.execute(sql); ok = False
        except sqlite3.DatabaseError as e:
            ok = "immutable" in str(e) or "append-only" in str(e)
        check("immutable: %s aborts" % nm, ok)
    rows = db.execute("SELECT inputs_json, inputs_sha256 FROM psr_replay_input").fetchall()
    check("every stored hash matches its canonical inputs", all(m.sha256_text(j) == h for j, h in rows), "%d inputs" % len(rows))
    orphan = db.execute("SELECT count(*) FROM psr_replay_result r LEFT JOIN psr_replay_input i USING(inputs_sha256) WHERE i.input_id IS NULL").fetchone()[0]
    check("every result is bound to a frozen input", orphan == 0)

    feat = ra["sample_call_id"]
    pub, ver, raw = db.execute("SELECT source_published_at_utc, version_no, raw_text FROM psr_call WHERE call_id=?", (feat,)).fetchone()
    check("publication time is the source's own, copied as given", pub == m.iso(m.SAMPLE_PUBLISHED))
    edit = db.execute("SELECT edited_text, changed_fields FROM psr_call_edit WHERE call_id=?", (feat,)).fetchone()
    inp = json.loads(db.execute("SELECT inputs_json FROM psr_replay_input WHERE call_id=?", (feat,)).fetchone()[0])
    check("edit kept and flagged; replay uses version 1 (24h, not the edited 48h)",
          ver == 1 and edit and "48h" in edit[0] and inp["call"]["horizon_sec"] == 86400
          and any(f.startswith("EDITED_LATER") for f in inp["call"]["flags"]))
    check("ambiguity and disclosed interest stay visible", any(f.startswith("AMBIGUOUS_ENTRY") for f in inp["call"]["flags"])
          and "DISCLOSED_INTEREST" in inp["call"]["flags"])
    n = m.normalise("Long SOL entry 230.00-231.00. Giving it 24h.")
    check("missing invalidation -> ineligible with a reason", not n["eligible"] and "invalidation" in (n["ineligible_reason"] or ""))
    n2 = m.normalise("Short SOL entry 230.00-231.00. Invalid above 229.00. Giving it 24h.")
    check("inconsistent invalidation -> ineligible", not n2["eligible"] and n2["ineligible_reason"].startswith("INCONSISTENT"))
    banned = {"velocity", "ratio", "unique", "baseline", "source_record", "verdict", "mean_excess", "rank"}
    check("mention velocity and source record never enter the replay inputs", not (banned & set(json.dumps(inp).replace('"', ' ').split())))

    # no lookahead / data-window discipline
    rows_px = m.make_prices(20261207); bars = m.Bars(rows_px)
    base = m.replay(inp, bars)
    exit_t = m.parse_iso(base["exit_at"])
    cut = m.Bars([r for r in rows_px if m.parse_iso(r[0]) <= exit_t])
    check("bars after the exit do not change the result", m.replay(inp, cut) == base)
    fill_t = m.parse_iso(base["fill_at"])
    late = [r if m.parse_iso(r[0]) <= fill_t else (r[0], r[1], r[2] * 1.2, r[3], r[4], r[5]) for r in rows_px]
    rl = m.replay(inp, m.Bars(late))
    check("the fill does not depend on anything after the fill bar", rl["fill_at"] == base["fill_at"] and rl["fill_price"] == base["fill_price"])
    pre = [(r[0], r[1] * 0.5, r[2] * 0.5, r[3] * 0.5, r[4] * 0.5, r[5]) if m.parse_iso(r[0]) < m.SAMPLE_PUBLISHED - timedelta(hours=1) else r for r in rows_px]
    check("bars before publication do not change the replay", m.replay(inp, m.Bars(pre)) == base)
    nf = [x for x in db.execute("SELECT net_return, bench_net_return, excess_return FROM psr_replay_result WHERE outcome='NO_FILL' AND bench_net_return IS NOT NULL")]
    check("intent-to-treat: a no-fill scores 0% against the benchmark", nf and all(abs(r[0]) < 1e-12 and abs(r[2] + r[1]) < 1e-12 for r in nf), "%d no-fills" % len(nf))

    # mention dedup
    men = [(1, "SOL/USDC", "x1", "c1", "2026-11-20T10:05:00Z", None), (2, "SOL/USDC", "x2", "c1", "2026-11-20T10:06:00Z", None),
           (3, "SOL/USDC", "x3", "c3", "2026-11-20T10:07:00Z", None)] + [(10 + k, "SOL/USDC", "x9", "c9", "2026-11-20T10:30:00Z", 1) for k in range(20)]
    v = m.velocity(men, m.parse_iso("2026-11-20T10:00:00Z"), 0, 0)[0]
    check("reposts and overlapping accounts are deduplicated", v["raw"] == 23 and v["unique"] == 2, "raw=%d unique=%d" % (v["raw"], v["unique"]))

    # map invariants
    results = [dict(call_id=r[0], published=r[1], eligible=bool(r[2]), outcome=r[3], excess=r[4], regime=bars.regime(m.parse_iso(r[1])))
               for r in db.execute("SELECT c.call_id, c.source_published_at_utc, c.eligible, x.outcome, x.excess_return FROM psr_call c"
                                   " JOIN psr_replay_input i USING(call_id) JOIN psr_replay_result x USING(inputs_sha256)")]
    mp, nh = m.build_map(bars, results)
    tot = {(tz, rg): tuple(sum(c[k] for c in mp[tz][rg]) for k in ("hours", "observed", "usable", "signals", "resolved"))
           for tz in m.DISPLAY_TZS for rg in m.REGIMES}
    check("switching time zone never changes the test window's totals",
          all(tot[(tz, rg)] == tot[("UTC", rg)] for tz in m.DISPLAY_TZS for rg in m.REGIMES) and nh == 720, str(tot[("UTC", "all")]))
    cells = {tz: next((c["d"], c["h"]) for c in mp[tz]["all"] if feat in c["call_ids"]) for tz in m.DISPLAY_TZS}
    check("the same idea moves cell with the display zone", cells == {"UTC": (1, 21), "Australia/Sydney": (2, 8), "America/New_York": (1, 16)}, str(cells))
    check("hours, usable hours, signals and outcomes are kept apart",
          all(c["usable"] <= c["observed"] <= c["hours"] and c["resolved"] <= c["eligible"] <= c["signals"] for tz in mp for rg in mp[tz] for c in mp[tz][rg]))
    check("sparse cells (< 3 scored) are flagged and carry no colour value",
          all(c["sparse"] == (c["resolved"] < 3) for c in mp["UTC"]["all"]) and any(c["sparse"] for c in mp["UTC"]["all"]))
    page = open(os.path.join(a, "idea_to_map.html"), encoding="utf-8").read()
    check("page labels synthetic data, prototype status and future adapters",
          all(s in page for s in ("SYNTHETIC", "PROTOTYPE", "not built (future)", "hypothesis for human review")) and "http" not in page.split("<script>")[1])
    return finish()


def finish():
    ok = all(R) and R
    print("\nIDEA_TO_MAP_TESTS %s %d/%d" % ("PASS" if ok else "FAIL", sum(R), len(R)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
