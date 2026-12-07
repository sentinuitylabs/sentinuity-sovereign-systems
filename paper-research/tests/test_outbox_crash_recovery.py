#!/usr/bin/env python3
"""Crash-recovery tests for the evidence outbox (offline, synthetic). Real child processes are killed with os._exit
at the dangerous points, then the parent recovers. Lease expiry is simulated by moving claim_until into the past
(the 30 s lease is not slept through). Run: python tests/test_outbox_crash_recovery.py"""
import importlib.util, os, sqlite3, subprocess, sys, tempfile, textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
spec = importlib.util.spec_from_file_location("qs", os.path.join(ROOT, "quickstart.py"))
qs = importlib.util.module_from_spec(spec); spec.loader.exec_module(qs)
from services import evidence_outbox as ob

RES = []
def check(name, ok, detail=""):
    RES.append(bool(ok)); print("%s %s  %s" % ("PASS" if ok else "FAIL", name, detail))

def child(code, root):
    """Run code in a fresh interpreter that dies with os._exit(9) where the code says so."""
    prog = textwrap.dedent("""
        import os, sys, sqlite3, importlib.util
        sys.path.insert(0, %r)
        spec = importlib.util.spec_from_file_location("qs", os.path.join(%r, "quickstart.py"))
        qs = importlib.util.module_from_spec(spec); spec.loader.exec_module(qs)
        from services import evidence_outbox as ob, exit_quote_gate as xqg
        root = %r
        mc = lambda: sqlite3.connect(os.path.join(root, "sentinuity_matrix.db"), timeout=5, isolation_level=None)
        tc = lambda: sqlite3.connect(os.path.join(root, "sentinuity_price_truth.db"), timeout=5, isolation_level=None)
    """ % (ROOT, ROOT, root)) + textwrap.dedent(code)
    return subprocess.run([sys.executable, "-I", "-c", prog], capture_output=True, text=True, timeout=120)

def setup(name):
    root = os.path.join(tempfile.mkdtemp(prefix="outbox_crash_"), name)
    mc, tc = qs.make_root(root)
    return root, mc, tc

def n_evidence(tc, pid):
    return qs.q1(tc, "SELECT COUNT(*) FROM exit_close_evidence WHERE position_id=?", (pid,))[0]

def outbox(mc, pid):
    return qs.q1(mc, "SELECT status, attempts, claim_until FROM exit_evidence_outbox WHERE outbox_key=?", ("close:%d" % pid,))

# C1 crash inside the close transaction (before COMMIT): nothing may survive
root, mc, tc = setup("c1")
qs.open_position(mc, 301, "FIX301", 25.0, 1.0)
p = child("""
    c = mc(); c.execute("BEGIN IMMEDIATE")
    c.execute("UPDATE paper_positions SET status='CLOSED', exit_price=0.95 WHERE id=301")
    c.execute("INSERT INTO paper_trades(position_id, side, price, value_usd, ts) VALUES(301,'SELL',0.95,-1.25,0)")
    ob.enqueue_close_in_txn(c, 301, exit_price=0.95, exit_reason="crash_test", exit_quote_audit=None, closure_mode="paper", now=0)
    os._exit(9)
""", root)
st = qs.q1(mc, "SELECT status FROM paper_positions WHERE id=301")[0]
sells = qs.q1(mc, "SELECT COUNT(*) FROM paper_trades WHERE position_id=301 AND side='SELL'")[0]
check("C1 crash before COMMIT: no close, no SELL, no outbox row", p.returncode == 9 and st == "OPEN" and sells == 0 and outbox(mc, 301) is None,
      "rc=%s status=%s sells=%d outbox=%s" % (p.returncode, st, sells, outbox(mc, 301)))

# C2 deliverer killed after writing evidence, before marking DELIVERED; recovery after lease expiry
root, mc, tc = setup("c2")
qs.open_position(mc, 302, "FIX302", 25.0, 1.0); qs.close_position(mc, 302, 0.95, "crash_test")
p = child("""
    orig = xqg.record_close_evidence
    def boom(*a, **k):
        r = orig(*a, **k); os._exit(9)
    xqg.record_close_evidence = boom
    ob.deliver_pending(mc, tc, ignore_backoff=True)
""", root)
s1 = outbox(mc, 302); e1 = n_evidence(tc, 302)
check("C2a killed after evidence write: evidence 1, outbox still PENDING and leased", p.returncode == 9 and e1 == 1 and s1[0] == "PENDING" and s1[2] is not None,
      "rc=%s evidence=%d outbox=%s" % (p.returncode, e1, s1[:2]))
r = ob.deliver_pending(mc, tc, ignore_backoff=True)
check("C2b live lease is respected (no second worker on the row)", r["delivered"] == 0 and r["skipped_claimed"] == 1, str(r))
c = mc(); c.execute("UPDATE exit_evidence_outbox SET claim_until=0 WHERE outbox_key='close:302'"); c.commit(); c.close()   # lease expired
r = ob.deliver_pending(mc, tc, ignore_backoff=True)
check("C2c after lease expiry: delivered once, still exactly 1 evidence row", r["delivered"] == 1 and n_evidence(tc, 302) == 1 and outbox(mc, 302)[0] == "DELIVERED",
      "%s evidence=%d" % (r, n_evidence(tc, 302)))
r = ob.deliver_pending(mc, tc, ignore_backoff=True)
check("C2d further passes deliver nothing", r["delivered"] == 0 and n_evidence(tc, 302) == 1, str(r))

# C3 deliverer killed after claiming, before writing evidence
root, mc, tc = setup("c3")
qs.open_position(mc, 303, "FIX303", 25.0, 1.0); qs.close_position(mc, 303, 0.95, "crash_test")
p = child("""
    xqg.record_close_evidence = lambda *a, **k: os._exit(9)
    ob.deliver_pending(mc, tc, ignore_backoff=True)
""", root)
check("C3a killed after claim: no evidence yet, row PENDING", p.returncode == 9 and n_evidence(tc, 303) == 0 and outbox(mc, 303)[0] == "PENDING")
c = mc(); c.execute("UPDATE exit_evidence_outbox SET claim_until=0 WHERE outbox_key='close:303'"); c.commit(); c.close()
r = ob.deliver_pending(mc, tc, ignore_backoff=True)
check("C3b recovered: delivered once", r["delivered"] == 1 and n_evidence(tc, 303) == 1 and outbox(mc, 303)[0] == "DELIVERED", str(r))

# C4 two processes deliver the same row at the same time
root, mc, tc = setup("c4")
for pid in range(311, 321):
    qs.open_position(mc, pid, "FIX%d" % pid, 25.0, 1.0); qs.close_position(mc, pid, 0.95, "race_test")
procs = []
for _ in range(2):
    procs.append(subprocess.Popen([sys.executable, "-I", "-c", textwrap.dedent("""
        import os, sys, sqlite3
        sys.path.insert(0, %r)
        from services import evidence_outbox as ob
        root = %r
        mc = lambda: sqlite3.connect(os.path.join(root, "sentinuity_matrix.db"), timeout=10, isolation_level=None)
        tc = lambda: sqlite3.connect(os.path.join(root, "sentinuity_price_truth.db"), timeout=10, isolation_level=None)
        r = ob.deliver_pending(mc, tc, ignore_backoff=True); print(r)
    """ % (ROOT, root))], stdout=subprocess.PIPE, text=True))
outs = [p.communicate(timeout=120)[0] for p in procs]
tot = qs.q1(tc, "SELECT COUNT(*), COUNT(DISTINCT position_id) FROM exit_close_evidence WHERE position_id BETWEEN 311 AND 320")
dl = qs.q1(mc, "SELECT COUNT(*) FROM exit_evidence_outbox WHERE status='DELIVERED' AND position_id BETWEEN 311 AND 320")[0]
check("C4 concurrent deliverers: 10 closes -> 10 evidence rows, 10 DELIVERED, no duplicates", tot == (10, 10) and dl == 10,
      "evidence=%s delivered=%d workers=%s" % (tot, dl, [o.strip() for o in outs]))

# C5 evidence already present (e.g. written by a crashed worker on another host): redelivery is a no-op insert
root, mc, tc = setup("c5")
qs.open_position(mc, 305, "FIX305", 25.0, 1.0); qs.close_position(mc, 305, 0.95, "crash_test")
r1 = ob.deliver_pending(mc, tc, ignore_backoff=True)
c = mc(); c.execute("UPDATE exit_evidence_outbox SET status='PENDING' WHERE outbox_key='close:305'"); c.commit(); c.close()   # mark lost
r2 = ob.deliver_pending(mc, tc, ignore_backoff=True)
check("C5 lost DELIVERED mark: redelivery keeps exactly 1 evidence row", r1["delivered"] == 1 and r2["delivered"] == 1 and n_evidence(tc, 305) == 1,
      "%s %s evidence=%d" % (r1, r2, n_evidence(tc, 305)))

ok = sum(RES)
print("OUTBOX_CRASH_RECOVERY %s %d/%d" % ("PASS" if ok == len(RES) else "FAIL", ok, len(RES)))
sys.exit(0 if ok == len(RES) else 1)
