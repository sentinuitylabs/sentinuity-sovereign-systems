#!/usr/bin/env python3
"""Sentinuity R5 public candidate - offline quickstart.

    python quickstart.py [--out DIR]

Question it answers: "What can we prove at the end of a paper run?"

Everything here is PAPER ONLY and uses SYNTHETIC data generated on the spot. No network, no keys,
no wallet, no order execution. Steps:

  1. Exactly-once close evidence (the R4 evidence outbox), followed for one synthetic close (#201):
     evidence DB locked -> close booked once -> evidence PENDING -> lock released -> delivered once
     -> final reconciliation PASS.
  2. Duplicate protection: a second enqueue and a second evidence write still leave exactly one row.
  3. SEPARATE TEST: an incomplete session (a close whose evidence was never written) must make the
     reconciliation tool FAIL (exit 1). A reconciler that cannot fail proves nothing.
  4. Substrate heatmap prototype rendered from a labelled FIXTURE database.
  5. Compatibility-scan prototype classifying recorded machine profiles (no install, no network).
  6. PROTOTYPE idea to map: one SYNTHETIC shared trade idea -> Public Setup Register -> frozen replay
     inputs -> paper replay vs matched benchmark after costs -> strategy map with drill-down.

Exit code 0 only if every check passed. Results: <out>/QUICKSTART_RESULT.json
"""
from __future__ import annotations

import argparse, json, os, sqlite3, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from services import evidence_outbox as ob      # noqa: E402
from services import exit_quote_gate as xqg     # noqa: E402

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append({"check": name, "ok": bool(ok), "detail": detail})
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, ("  (%s)" % detail) if detail else ""))
    return ok


def make_root(path):
    os.makedirs(path, exist_ok=True)
    for fn in ("sentinuity_matrix.db", "sentinuity_price_truth.db"):
        p = os.path.join(path, fn)
        if os.path.exists(p):
            os.remove(p)
    m = sqlite3.connect(os.path.join(path, "sentinuity_matrix.db"))
    m.executescript(open(os.path.join(HERE, "migrations", "0001_synthetic_paper_ledger.sql"), encoding="utf-8").read())
    ob.ensure_outbox_schema(m)
    m.commit(); m.close()
    mc = lambda: sqlite3.connect(os.path.join(path, "sentinuity_matrix.db"), timeout=2)
    tc = lambda: sqlite3.connect(os.path.join(path, "sentinuity_price_truth.db"), timeout=0.2)
    res = xqg.ensure_evidence_schema(tc)
    if res is not True:
        raise RuntimeError("evidence schema: %s" % res)
    return mc, tc


def open_position(mc, pid, sym, size, price):
    c = mc()
    c.execute("INSERT INTO paper_positions(id, token_symbol, status, size_usd, entry_price, opened_at) VALUES(?,?,?,?,?,?)",
              (pid, sym, "OPEN", size, price, time.time()))
    c.execute("INSERT INTO paper_trades(position_id, side, price, value_usd, ts) VALUES(?,?,?,?,?)", (pid, "BUY", price, size, time.time()))
    c.commit(); c.close()


def close_position(mc, pid, exit_price, reason, with_outbox=True):
    """One transaction: position CLOSED + one SELL row + outbox row. Mirrors the engine's close contract."""
    c = mc()
    c.execute("BEGIN IMMEDIATE")
    size, entry = c.execute("SELECT size_usd, entry_price FROM paper_positions WHERE id=? AND status='OPEN'", (pid,)).fetchone()
    pnl = round(size * (exit_price / entry - 1.0), 6)
    now = time.time()
    c.execute("UPDATE paper_positions SET status='CLOSED', exit_price=?, realised_pnl_usd=?, exit_reason=?, closed_at=? WHERE id=?",
              (exit_price, pnl, reason, now, pid))
    c.execute("INSERT INTO paper_trades(position_id, side, price, value_usd, ts) VALUES(?,?,?,?,?)", (pid, "SELL", exit_price, pnl, now))
    if with_outbox:
        audit = {"evidence_id": "xq:%d:synthetic" % pid, "source": "synthetic_quote", "age_sec": 1.5}
        ob.enqueue_close_in_txn(c, pid, exit_price=exit_price, exit_reason=reason, exit_quote_audit=audit,
                                closure_mode="paper", now=now)
    c.execute("COMMIT"); c.close()
    return pnl


def q1(conn_f, sql, args=()):
    c = conn_f()
    try:
        return c.execute(sql, args).fetchone()
    finally:
        c.close()


def reconcile_cli(root):
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "tools", "evidence_reconcile.py"), "--root", root],
                       capture_output=True, text=True, timeout=120)
    try:
        return p.returncode, json.loads(p.stdout)
    except Exception:
        return p.returncode, {"raw": p.stdout[-2000:], "stderr": p.stderr[-2000:]}


def step_exactly_once(out):
    root = os.path.join(out, "run_exactly_once")
    mc, tc = make_root(root)
    open_position(mc, 201, "FIX201", 25.0, 1.00)
    tpath = os.path.join(root, "sentinuity_price_truth.db")
    holder = sqlite3.connect(tpath, timeout=0.2, isolation_level=None)
    holder.execute("BEGIN EXCLUSIVE")
    probe_err = ""
    try:
        p = sqlite3.connect(tpath, timeout=0.2); p.execute("INSERT INTO exit_close_evidence(position_id) VALUES(-1)"); p.commit(); p.close()
    except sqlite3.OperationalError as exc:
        probe_err = str(exc)
    check("1a lock held: probe write refused", "locked" in probe_err, probe_err)
    pnl = close_position(mc, 201, 0.956, "synthetic_stop_loss")
    st = ob.after_close_commit(mc, tc, 201, exit_price=0.956, exit_reason="synthetic_stop_loss",
                               exit_quote_audit={"evidence_id": "xq:201:synthetic", "source": "synthetic_quote", "age_sec": 1.5},
                               closure_mode="paper")
    sells = q1(mc, "SELECT COUNT(*) FROM paper_trades WHERE position_id=201 AND side='SELL'")[0]
    status = q1(mc, "SELECT status FROM paper_positions WHERE id=201")[0]
    check("1b booked once while locked", status == "CLOSED" and sells == 1, "status=%s sells=%d pnl=%.4f" % (status, sells, pnl))
    row = q1(mc, "SELECT status, attempts, last_error FROM exit_evidence_outbox WHERE outbox_key='close:201'")
    check("1c evidence pending", st == "PENDING" and row[0] == "PENDING" and row[1] >= 1 and "locked" in (row[2] or ""),
          "after_close_commit=%s outbox=%s attempts=%s" % (st, row[0], row[1]))
    holder.execute("ROLLBACK"); holder.close()
    p = sqlite3.connect(tpath, timeout=2); p.execute("SELECT COUNT(*) FROM exit_close_evidence").fetchone(); p.close()
    check("1d lock released", q1(mc, "SELECT status FROM exit_evidence_outbox WHERE outbox_key='close:201'")[0] == "PENDING")
    tc2 = lambda: sqlite3.connect(tpath, timeout=2)
    first = ob.deliver_pending(mc, tc2, ignore_backoff=True)
    more = [ob.deliver_pending(mc, tc2, ignore_backoff=True)["delivered"] for _ in range(5)]
    n_ev = q1(tc2, "SELECT COUNT(*) FROM exit_close_evidence WHERE outbox_key='close:201'")[0]
    check("1e delivered once", first["delivered"] == 1 and sum(more) == 0 and n_ev == 1,
          "first=%d later=%s evidence_rows=%d" % (first["delivered"], more, n_ev))
    # duplicate protection
    c = mc(); c.execute("BEGIN IMMEDIATE")
    ob.enqueue_close_in_txn(c, 201, exit_price=0.956, exit_reason="dup", exit_quote_audit=None, closure_mode="paper", now=time.time())
    c.execute("COMMIT"); c.close()
    xqg.record_close_evidence(tc2, 201, exit_price=0.956, exit_reason="dup", evidence_id="", quote_source="", quote_age_sec=None,
                              closure_mode="paper", outbox_key="close:201")
    n_ob = q1(mc, "SELECT COUNT(*) FROM exit_evidence_outbox WHERE outbox_key='close:201'")[0]
    n_ev = q1(tc2, "SELECT COUNT(*) FROM exit_close_evidence WHERE position_id=201")[0]
    check("2  duplicate enqueue/write ignored", n_ob == 1 and n_ev == 1, "outbox_rows=%d evidence_rows=%d" % (n_ob, n_ev))
    rc, rep = reconcile_cli(root)
    b = rep.get("before", {})
    check("1f final reconciliation PASS", rc == 0 and b.get("closed") == 1 and b.get("with_evidence") == 1 and b.get("completeness") == 1.0,
          "rc=%d closed=%s with_evidence=%s completeness=%s" % (rc, b.get("closed"), b.get("with_evidence"), b.get("completeness")))
    return {"root": "run_exactly_once", "reconcile": b}


def step_incomplete(out):
    root = os.path.join(out, "run_incomplete_SEPARATE_TEST")
    mc, tc = make_root(root)
    for pid in (1001, 1002, 1003):
        open_position(mc, pid, "FIX%d" % pid, 10.0, 1.0)
    close_position(mc, 1001, 1.02, "synthetic_take_profit")
    ob.deliver_pending(mc, tc, ignore_backoff=True)
    close_position(mc, 1002, 0.97, "synthetic_stop_loss", with_outbox=False)    # legacy close, evidence never written
    close_position(mc, 1003, 0.99, "synthetic_time_exit")                         # outbox row, never delivered
    rc, rep = reconcile_cli(root)
    b = rep.get("before", {})
    check("3  SEPARATE TEST incomplete session is NOT reconciled", rc == 1 and b.get("closed") == 3 and b.get("with_evidence") == 1,
          "rc=%d closed=%s with_evidence=%s counts=%s" % (rc, b.get("closed"), b.get("with_evidence"), b.get("counts")))
    return {"root": "run_incomplete_SEPARATE_TEST", "reconcile": b}


def step_heatmap(out):
    d = os.path.join(HERE, "prototypes", "substrate_heatmap")
    hdir = os.path.join(out, "heatmap_FIXTURE"); os.makedirs(hdir, exist_ok=True)
    db, truth = os.path.join(hdir, "substrate_FIXTURE.db"), os.path.join(hdir, "fixture_truth.json")
    for f in (db,):
        if os.path.exists(f):
            os.remove(f)
    a = subprocess.run([sys.executable, "-I", os.path.join(d, "make_fixture.py"), db, truth], capture_output=True, text=True, timeout=120)
    html_p, js = os.path.join(hdir, "substrate_heatmap_FIXTURE.html"), os.path.join(hdir, "substrate_heatmap_FIXTURE.json")
    b = subprocess.run([sys.executable, "-I", os.path.join(d, "substrate_heatmap.py"), "--db", db, "--html", html_p, "--json", js],
                       capture_output=True, text=True, timeout=120)
    html = open(html_p, encoding="utf-8").read() if os.path.exists(html_p) else ""
    check("4  heatmap renders from FIXTURE and is labelled", a.returncode == 0 and b.returncode == 0 and "FIXTURE" in html.upper(),
          "make_fixture rc=%d render rc=%d html_bytes=%d" % (a.returncode, b.returncode, len(html)))
    return {"html": "heatmap_FIXTURE/substrate_heatmap_FIXTURE.html"}


def step_compat(out):
    d = os.path.join(HERE, "prototypes", "compat_scan")
    inst = os.path.join(HERE, "prototypes", "installer_preflight")
    res = {}
    for fx, want in (("windows_ok.json", 0), ("python_3_9.json", 1)):
        p = subprocess.run([sys.executable, "-I", os.path.join(d, "compat_scan.py"), "--installer", inst, "--facts",
                            os.path.join(d, "fixtures", fx), "--json", os.path.join(out, "compat_" + fx)],
                           capture_output=True, text=True, timeout=120)
        res[fx] = p.returncode
        check("5  compat scan fixture %s -> exit %d" % (fx, want), p.returncode == want, "rc=%d" % p.returncode)
    return res


def step_idea_to_map(out):
    sys.path.insert(0, os.path.join(HERE, "prototypes", "idea_to_map"))
    import idea_to_map as itm
    d = os.path.join(out, "idea_to_map_SYNTHETIC")
    sub = os.path.relpath(os.path.join(out, "heatmap_FIXTURE", "substrate_heatmap_FIXTURE.html"), d).replace(os.sep, "/")
    r = itm.demo(d, substrate_html=sub)
    s = r["sample"]
    check("6  idea to map: sample idea captured, frozen, replayed and placed on the map",
          s["outcome"] == "RESOLVED" and len(r["sample_inputs_sha256"]) == 64 and r["featured_cell_utc"]["hours"] > 0
          and os.path.exists(os.path.join(d, "idea_to_map.html")),
          "inputs %s... replay %s vs benchmark %+.2f%% -> %+.2f%%; cell scored=%d sparse=%s" % (
              r["sample_inputs_sha256"][:12], s["outcome"], 100 * s["bench"], 100 * s["excess"],
              r["featured_cell_utc"]["resolved"], r["featured_cell_utc"]["sparse"]))
    return {"html": "idea_to_map_SYNTHETIC/idea_to_map.html", "sample_inputs_sha256": r["sample_inputs_sha256"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "quickstart_out"))
    a = ap.parse_args()
    out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    print("Sentinuity R5 public candidate - offline quickstart (PAPER ONLY, SYNTHETIC DATA)\n")
    result = {"version": "R5.1-public-candidate-20261207", "python": sys.version.split()[0], "platform": sys.platform}
    for name, fn in (("exactly_once", step_exactly_once), ("incomplete_separate_test", step_incomplete),
                     ("heatmap_fixture", step_heatmap), ("compat_scan", step_compat),
                     ("idea_to_map_prototype", step_idea_to_map)):
        try:
            result[name] = fn(out)
        except Exception as exc:
            check("%s raised" % name, False, "%s: %s" % (type(exc).__name__, exc))
    result["checks"] = CHECKS
    result["passed"] = sum(c["ok"] for c in CHECKS)
    result["failed"] = sum(not c["ok"] for c in CHECKS)
    result["verdict"] = "PASS" if CHECKS and not result["failed"] else "FAIL"
    json.dump(result, open(os.path.join(out, "QUICKSTART_RESULT.json"), "w", encoding="utf-8"), indent=1, default=str)
    print("\nQUICKSTART %s  %d passed, %d failed" % (result["verdict"], result["passed"], result["failed"]))
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
