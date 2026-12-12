"""Research Commons command line.

  python3 -m commons quickstart                 validate, replay and verify the example rule sets
  python3 -m commons validate RULESET.json      check a rule set against the format
  python3 -m commons replay RULESET.json [--out RESULT.json]
  python3 -m commons verify RESULT.json         re-run the replay and confirm the same digest
  python3 -m commons verify-all                 verify every committed result (used by CI)
  python3 -m commons features                   list the features a rule set may use
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import fixtures, replay, schema

HERE = Path(__file__).resolve().parents[1]


def _summary(r):
    m = r["metrics"]; a, d, e = m["all"], m["development"], m["evaluation"]
    fmt = lambda x: "n/a" if x is None else f"{x:+.3f}%"
    return (f"{r['ruleset']['id']} {r['ruleset']['version']}: {a['trades']} simulated trades, mean {fmt(a['mean_return_pct'])} "
            f"(development {fmt(d['mean_return_pct'])}, evaluation {fmt(e['mean_return_pct'])}); "
            f"random-entry baseline {fmt(r['baseline_random_entries']['mean_return_pct'])}; "
            f"abstentions {sum(r['abstentions'].values())}")


def _verify(result_path: Path) -> tuple[bool, str]:
    stored = json.loads(result_path.read_text())
    if replay.digest(stored) != stored.get("digest"):
        return False, f"{result_path.name}: stored digest does not match its own contents (edited by hand?)"
    rs_path = HERE / "rulesets" / stored["ruleset_path"] if "ruleset_path" in stored else None
    if rs_path is None or not rs_path.is_file():
        return False, f"{result_path.name}: ruleset_path missing or file not found"
    fresh = replay.run(rs_path); fresh["ruleset_path"] = stored["ruleset_path"]; fresh["digest"] = replay.digest(fresh)
    if fresh["digest"] != stored["digest"]:
        return False, f"{result_path.name}: re-running the replay gives a different result (not reproducible)"
    return True, f"{result_path.name}: reproduced exactly (digest {fresh['digest'][:16]}…)"


def _replay_to(rs_path: Path, out: Path | None):
    r = replay.run(rs_path)
    r["ruleset_path"] = rs_path.resolve().relative_to((HERE / "rulesets").resolve()).as_posix()
    r["digest"] = replay.digest(r)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(r, indent=1, sort_keys=True) + "\n")
    return r


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    cmd = a[0] if a else "help"
    try:
        if cmd == "features":
            for k, v in schema.FEATURES.items(): print(f"  {k:<15} {v}")
            return 0
        if cmd == "validate" and len(a) == 2:
            rs, sha = schema.load(a[1]); print(f"VALID  {rs['id']} {rs['version']}  sha256 {sha}"); return 0
        if cmd == "replay" and len(a) in (2, 4):
            out = Path(a[3]) if len(a) == 4 and a[2] == "--out" else None
            r = _replay_to(Path(a[1]), out); print(_summary(r)); print(r["disclaimer"])
            if out: print(f"written {out}")
            return 0
        if cmd == "verify" and len(a) == 2:
            ok, msg = _verify(Path(a[1])); print(("PASS  " if ok else "FAIL  ") + msg); return 0 if ok else 1
        if cmd == "verify-all":
            res = sorted((HERE / "results").rglob("*.result.json")); bad = 0
            for p in res:
                ok, msg = _verify(p); bad += not ok; print(("PASS  " if ok else "FAIL  ") + msg)
            print(f"VERIFY-ALL {'PASS' if bad == 0 and res else 'FAIL'}  {len(res) - bad}/{len(res)} results reproduced")
            return 0 if bad == 0 and res else 1
        if cmd == "quickstart":
            fixtures.load()
            print("fixtures: synthetic-v1 verified against its manifest (synthetic data only)")
            ok_all = True
            for rs_path in sorted((HERE / "rulesets" / "examples").glob("*.json")):
                schema.load(rs_path)
                r = _replay_to(rs_path, None); print("  " + _summary(r))
                stored = HERE / "results" / "examples" / (rs_path.stem + ".result.json")
                if stored.is_file():
                    ok, msg = _verify(stored); ok_all &= ok; print("  " + ("PASS  " if ok else "FAIL  ") + msg)
            print(replay.DISCLAIMER)
            print("QUICKSTART " + ("PASS" if ok_all else "FAIL")); return 0 if ok_all else 1
    except (schema.RuleSetError, fixtures.FixtureError) as e:
        print(f"REJECTED  {e}"); return 2
    print(__doc__); return 0 if cmd in ("help", "-h", "--help") else 64


if __name__ == "__main__":
    raise SystemExit(main())
