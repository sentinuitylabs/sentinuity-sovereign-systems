"""Sentinuity Research Foundry (SL101) command line. PAPER ONLY. Every command passes the permission check.

  python3 -m foundry gate DS-004 experiment_campaign        explain a gate decision
  python3 -m foundry discover DS-004                        metadata only (card, licence, revision, file list) - no data
  python3 -m foundry verify-source DS-004 <revision> --owner   OWNER: approve a discovered revision after reading the card
  python3 -m foundry fetch DS-004 [--budget-gb 2] [--files a,b]   pinned, hash-checked download into the private store
  python3 -m foundry ingest DS-004 [--profile ds004_trades]  sandboxed ingestion of every verified file
  python3 -m foundry campaign campaigns/C-001-....json [--mode dev|final] [--buckets 16]
  python3 -m foundry wallets C-001-...                      wallet quality + graph from the campaign's bucket cache
  python3 -m foundry review campaign <campaign_id> | review dataset DS-004
  python3 -m foundry scouts [--scout market] [--interfaces github,arxiv,codebase] [--tree PATH] [--limit 12]
  python3 -m foundry capabilities                           research capability discovery (JSON)
  python3 -m foundry pressure                               would research yield to the engine right now?
  python3 -m foundry lattice [--port 8792]                  read-only Living Lattice on 127.0.0.1
Roles: --role openclaw|grokbot|scout_agent|... (default operator commands run as 'owner' only when --owner is given,
otherwise as 'arena_worker'/'scout_agent' as appropriate).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from . import arena, continuity, council, events, fetch, gate, ingest, lattice, overnight, permissions, scouts, wallets

ROOT = Path(__file__).resolve().parents[1]


def _opt(a, name, default=None):
    if name in a:
        i = a.index(name); v = a[i + 1]; del a[i:i + 2]; return v
    return default


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    owner = "--owner" in a
    if owner: a.remove("--owner")
    role = _opt(a, "--role", "owner" if owner else None)
    cmd = a[0] if a else "help"
    audit = gate.STATE
    try:
        if cmd == "gate":
            d = gate.decide(a[1], a[2]); events.emit("datasets>gate", "decision", f"{a[1]}/{a[2]} {'allow' if d.allowed else 'deny'}")
            print(json.dumps(d.__dict__, indent=1, default=list)); return 0 if d.allowed else 3
        if cmd == "discover":
            permissions.check(role or "scout_agent", "read_status", audit_dir=audit)
            s = fetch.discover(a[1]); events.emit("datasets>gate", "discover", f"{a[1]} rev {s['revision'][:12]}")
            print(json.dumps({k: s[k] for k in ("dataset_id", "repo_id", "revision", "publisher_observed", "licence_observed", "licence_text_source", "data_bytes", "gated")}, indent=1))
            print(f"{len(s['files'])} files; data {s['data_bytes']/1e9:.2f} GB. Read the card at {gate.STATE}/discovery/{a[1]}/{s['revision']}/README.md, then (owner) verify-source.")
            return 0
        if cmd == "verify-source":
            permissions.check(role or "arena_worker", "verify_source_approve", audit_dir=audit)
            rec = fetch.verify_source(a[1], a[2], approved_by="owner"); print(json.dumps({k: rec[k] for k in ("dataset_id", "repo_id", "revision", "licence_observed")}, indent=1))
            print(f"{len(rec['files'])} data files pinned."); return 0
        if cmd == "fetch":
            permissions.check(role or "arena_worker", "run_experiment", audit_dir=audit)
            budget = float(_opt(a, "--budget-gb", "2")); files = _opt(a, "--files"); files = files.split(",") if files else None
            got = fetch.fetch(a[1], files=files, budget_bytes=int(budget * 1e9)); print("\n".join(got)); return 0
        if cmd == "ingest":
            permissions.check(role or "arena_worker", "run_experiment", audit_dir=audit)
            prof = _opt(a, "--profile", {"DS-004": "ds004_trades", "DS-003": "ds003_launches"}.get(a[1]))
            vrec, _ = gate.load_verification(a[1]); ok = True
            for f in vrec["files"]:
                if not f["path"].endswith(".parquet"): continue
                src = gate.DATA_ROOT / a[1] / vrec["revision"] / f["path"]
                out = gate.DATA_ROOT / "norm" / a[1] / Path(f["path"]).stem
                r = ingest.ingest_file(a[1], src, "parquet", prof, out); ok &= bool(r.get("ok"))
                print(json.dumps({k: r.get(k) for k in ("file", "ok", "rows", "seconds", "peak_rss_mb", "network_namespace", "error", "missing")}))
            return 0 if ok else 1
        if cmd == "campaign":
            permissions.check(role or "arena_worker", "run_experiment", audit_dir=audit)
            spec = json.loads(Path(a[1]).read_text()); mode = _opt(a, "--mode", "final"); bk = int(_opt(a, "--buckets", "64"))
            job = continuity.Job(f"campaign-{spec['campaign_id']}-{mode}"); job.acquire()
            y = continuity.Yielder(on_wait=lambda p: job.checkpoint(waiting=p["reasons"]))
            try:
                r = arena.run(spec, gate.STATE / "campaigns" / spec["campaign_id"], gate.DATA_ROOT / "norm" / spec["dataset_id"], mode=mode, buckets=bk, yield_fn=y)
                job.finish(result_digest=r["digest"])
            except Exception as e:
                job.finish(status="FAILED", error=f"{type(e).__name__}: {e}"); raise
            print(json.dumps({k: r[k] for k in ("campaign_id", "evidence_label", "decisions", "eval_set_sha256", "pbo", "digest", "runtime_s")}, indent=1, default=str))
            for sid, m in r["strategies"].items(): print(f"  {sid:32s} n={m['n']:5d} mean={m['mean_return_pct'] if m['mean_return_pct'] is None else round(m['mean_return_pct'], 2)} q={m['q_bh']}")
            for sid, b in r["blocked"].items(): print(f"  {sid:32s} BLOCKED: {b['why']}")
            return 0
        if cmd == "wallets":
            permissions.check(role or "arena_worker", "run_experiment", audit_dir=audit)
            spec_id = a[1]; work = gate.DATA_ROOT / "norm" / f"_arena_buckets_{spec_id}"
            res = wallets.analyse(sorted(work.glob("bucket-*.parquet")))
            p = wallets.write_private(res, gate.DATA_ROOT / "wallets" / spec_id)
            pub = {"edges": [{"a": e["a"][:4] + "…" + e["a"][-4:], "b": e["b"][:4] + "…" + e["b"][-4:], "confidence": e["confidence"], "shared": e["shared_mints"]} for e in res["edges"][:120]],
                   "funding": "BLOCKED (no transfer data)", "label": "Derived from gate-approved trade records; descriptive, ex post.", "aggregate": wallets.public_aggregate(res)}
            (gate.STATE / "wallets").mkdir(parents=True, exist_ok=True); (gate.STATE / "wallets" / "graph_public.json").write_text(json.dumps(pub))
            events.emit("arena>wallets", "wallet_evidence", f"{res['qualified_wallets']} wallets, {len(res['edges'])} edges")
            print(json.dumps(pub["aggregate"], indent=1)); print("private evidence:", p); return 0
        if cmd == "review":
            permissions.check(role or "council_agent", "submit_review", audit_dir=audit)
            if a[1] == "campaign":
                rp = sorted((gate.STATE / "campaigns" / a[2]).glob("RESULT_*.json"))[-1]; rec = council.save(council.review_campaign(rp))
            else:
                rec = council.save(council.review_dataset(a[2]))
            print(json.dumps({k: rec[k] for k in ("subject", "verdict", "rationale", "covered_dimensions")}, indent=1)); return 0
        if cmd == "scouts":
            permissions.check(role or "scout_agent", "run_scout", audit_dir=audit)
            ifs = tuple((_opt(a, "--interfaces", "github,arxiv,x,docs,codebase")).split(","))
            r = scouts.run(scout=_opt(a, "--scout"), interfaces=ifs, limit=int(_opt(a, "--limit", "12")), codebase_tree=_opt(a, "--tree"))
            for x in r["runs"]: print(f"{x['status']:12s} {x['interface']:9s} {x['topic']:32s} results={x.get('results')} {x.get('error', '')[:80]}")
            print(f"evidence gaps: {r['gaps']}"); return 0
        if cmd == "capabilities":
            print(json.dumps(continuity.discover(), indent=1)); return 0
        if cmd == "prelaunch":
            permissions.check(role or "dashboard", "read_status", audit_dir=audit)
            r = overnight.prelaunch()
            for c in r["checks"]: print(f"{c['status']:7s} {c['check']:34s} {c['detail'][:170]}")
            lr = r.get("last_trading_run")
            if lr:
                print(f"\nlast trading run {lr['run_id']}: {lr.get('run_end_line') or 'no APPROVED_RUN_END line'}")
                for x in (lr["exposure"].get("records") or []): print(f"   record {x['record']:24s} {x['classification']}")
                print(f"   exposure evidence: {json.dumps(lr['exposure'].get('provenance'), default=str)}")
            av = r["accounting_views"]
            print(f"\nengine-booked simulated P&L (last run): {av['engine_booked_simulated_pnl_usd']}")
            print(f"campaign accounting: {json.dumps(av['campaign_accounting'], default=str)}")
            print(f"executable-quote evidence: {json.dumps(av['executable_quote_evidence'], default=str)}")
            p = gate.STATE / "prelaunch"; p.mkdir(parents=True, exist_ok=True); f = p / f"prelaunch_{time.strftime('%Y%m%dT%H%M%S')}.json"
            f.write_text(json.dumps(r, indent=1, default=str))
            print(f"\nVERDICT: {r['verdict']}   (saved {f})")
            for x in r["blocking"]: print(f"  blocking: {x[:200]}")
            return {"READY": 0, "READY_AFTER_OWNER_STEPS": 5}.get(r["verdict"], 4)
        if cmd == "overnight":
            permissions.check(role or "arena_worker", "run_experiment", audit_dir=audit)
            r = overnight.record(float(_opt(a, "--hours", "10")), interval_s=int(_opt(a, "--interval", "600")), wait_start_s=int(_opt(a, "--wait-start", "2700")))
            print(json.dumps(r, indent=1, default=str)); return 0 if r.get("bound_session") else 6
        if cmd == "pressure":
            print(json.dumps(continuity.pressure(), indent=1)); return 0
        if cmd == "lattice":
            permissions.check("dashboard", "read_status"); lattice.serve(port=int(_opt(a, "--port", "8792"))); return 0
    except (permissions.PermissionDenied, gate.GateDenied, arena.ArenaError, ingest.IngestError, fetch.FetchError) as e:
        print(f"REFUSED  {type(e).__name__}: {e}"); return 2
    print(__doc__); return 0 if cmd in ("help", "-h", "--help") else 64


if __name__ == "__main__":
    raise SystemExit(main())
