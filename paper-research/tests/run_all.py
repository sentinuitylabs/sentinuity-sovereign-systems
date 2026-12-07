#!/usr/bin/env python3
"""Run every offline check of the public candidate. Exit 0 only if all pass (and the runner itself is
shown to fail when a child fails, so a broken check cannot report success).

    python tests/run_all.py [--json out.json]
"""
from __future__ import annotations
import argparse, json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def run(name, argv, want_rc=0, must_contain=None, cwd=None):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=600, cwd=cwd or ROOT)
        rc, out = p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        rc, out = -999, "%s: %s" % (type(exc).__name__, exc)
    ok = rc == want_rc and (must_contain is None or must_contain in out)
    print("%s  %s  (rc=%s, expected %s)" % ("PASS" if ok else "FAIL", name, rc, want_rc))
    if not ok:
        print("    " + "\n    ".join(out.strip().splitlines()[-15:]))
    return {"name": name, "ok": ok, "rc": rc, "want_rc": want_rc, "tail": out.strip().splitlines()[-5:]}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--json"); a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="sentinuity_r5_tests_")
    res = []
    # 0. runner self-test: a failing child must be recorded as a failure
    st = run("runner self-test probe (this line SHOULD read FAIL)", [PY, "-I", "-c", "import sys; sys.exit(1)"])
    self_test_ok = (st["ok"] is False)
    print("%s  runner self-test: a failing child is reported as FAIL" % ("PASS" if self_test_ok else "FAIL"))
    res.append(run("offline quickstart", [PY, "-I", os.path.join(ROOT, "quickstart.py"), "--out", os.path.join(tmp, "qs")],
                   must_contain="QUICKSTART PASS"))
    # test_compat_scan.py regenerates its fixtures from this machine, so it runs on a temp copy (the tree stays unchanged)
    cs = os.path.join(tmp, "compat_scan"); shutil.copytree(os.path.join(ROOT, "prototypes", "compat_scan"), cs)
    res.append(run("compat_scan prototype tests (temp copy)", [PY, "-I", os.path.join(cs, "test_compat_scan.py"),
                                                   os.path.join(ROOT, "prototypes", "installer_preflight")], must_contain="PASS"))
    res.append(run("public_setup_register schema test", [PY, "-I", os.path.join(ROOT, "prototypes", "public_setup_register", "test_schema.py")]))
    res.append(run("idea_to_map prototype tests", [PY, "-I", os.path.join(ROOT, "prototypes", "idea_to_map", "test_idea_to_map.py")],
                   must_contain="IDEA_TO_MAP_TESTS PASS"))
    res.append(run("evidence outbox crash-recovery tests (killed processes, concurrent deliverers)",
                   [PY, "-I", os.path.join(ROOT, "tests", "test_outbox_crash_recovery.py")], must_contain="OUTBOX_CRASH_RECOVERY PASS"))
    res.append(run("release content check", [PY, "-I", os.path.join(ROOT, "release_check.py")], must_contain="RELEASE_CHECK PASS"))
    # negative control: a planted signer/secret file must make the release check fail
    neg = os.path.join(tmp, "planted")
    shutil.copytree(ROOT, neg, ignore=shutil.ignore_patterns("__pycache__", "quickstart_out", ".git", ".venv", "venv"))
    with open(os.path.join(neg, "services", "planted_signer.py"), "w", encoding="utf-8") as f:
        f.write("from sol" + "ders.key" + "pair import Key" + "pair\nOWNER = '" + "/ho" + "me/someone'\n")
    res.append(run("release check rejects a planted signer file", [PY, "-I", os.path.join(neg, "release_check.py"), "--root", neg],
                   want_rc=1, must_contain="RELEASE_CHECK FAIL"))
    shutil.rmtree(tmp, ignore_errors=True)
    passed = sum(r["ok"] for r in res) + (1 if self_test_ok else 0)
    total = len(res) + 1
    verdict = "PASS" if passed == total else "FAIL"
    print("\nRUN_ALL %s %d/%d" % (verdict, passed, total))
    if a.json:
        json.dump({"verdict": verdict, "passed": passed, "total": total, "runner_self_test": self_test_ok, "results": res},
                  open(a.json, "w", encoding="utf-8"), indent=1)
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
