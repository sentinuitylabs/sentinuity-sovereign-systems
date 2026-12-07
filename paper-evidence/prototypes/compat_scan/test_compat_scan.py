"""Tests for compat_scan.py. Usage: python3 -I test_compat_scan.py <3_installer dir> [--json out.json]"""
import copy, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
INST = os.path.abspath(sys.argv[1])
sys.path.insert(0, HERE)
import compat_scan as CS  # noqa: E402

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append({"name": name, "pass": bool(cond), "detail": detail})
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  :: " + str(detail)[:400]), flush=True)


# 1. live scan on this computer, under an audit hook: no network, nothing left behind
root = os.path.join(tempfile.mkdtemp(prefix="r5scan_"), "Sentinuity Labs ü")
hook = ("import sys, json\nev=[]\nsys.addaudithook(lambda e,a: ev.append([e, str(a[1]) if e=='socket.connect' else str(a[0])]) if e in ('socket.connect','urllib.Request','http.client.connect') else None)\n"
        "import runpy\nsys.argv=['compat_scan.py','--installer',sys.argv[1],'--root',sys.argv[2],'--json',sys.argv[3]]\n"
        "try:\n    runpy.run_path(sys.argv[0] if False else %r, run_name='__main__')\nexcept SystemExit:\n    pass\nprint('@@'+json.dumps(ev))\n") % os.path.join(HERE, "compat_scan.py")
out_json = os.path.join(tempfile.mkdtemp(prefix="r5scanout_"), "scan.json")
p = subprocess.run([sys.executable, "-I", "-c", hook, INST, root, out_json], capture_output=True, text=True, timeout=120)
ev = json.loads([l for l in p.stdout.splitlines() if l.startswith("@@")][-1][2:])
live = json.load(open(out_json))
check("live scan: no network connection was attempted", not ev, ev)
check("live scan: nothing is left in the install location afterwards", not os.path.exists(root), os.listdir(os.path.dirname(root)))
check("live scan: this Linux x86_64 machine supports the smallest install (offline replay)", live["smallest_supported_install"] == "offline_replay", live["summary"])
check("live scan: connected paper is never offered, and says why", live["tiers"]["connected_paper"]["supported"] is False and len(live["tiers"]["connected_paper"]["why"]) == 2)
check("live scan: the explanation states the measured footprint", "measured" in live["summary"] and "1 MB" in live["summary"], live["summary"])
check("live scan: text output is plain and names every tier", all(t in p.stdout for t in ("Offline replay and review", "Local dashboards", "Connected paper")))

# 2. recorded machine profiles (FIXTURES; not real machines)
base = copy.deepcopy(live["facts"])
base.update({"os": "Windows", "arch": "AMD64", "python": "3.12.8", "admin": False, "browser": True, "fixture": "Windows 11 x64 profile (FIXTURE)"})
base["checks"]["os_arch"] = {"status": "pass", "detail": "Windows amd64"}
base["checks"]["python_version"] = {"status": "pass", "detail": "3.12 (supported 3.10-3.14)"}
base["checks"]["optional:streamlit"] = {"status": "info", "detail": "not installed"}


def prof(**changes):
    f = copy.deepcopy(base)
    for k, v in changes.items():
        if k.startswith("check_"):
            f["checks"][k[6:].replace("__", ":")] = v
        else:
            f[k] = v
    return f


cases = {
    "windows_ok": prof(),
    "python_3_9": prof(python="3.9.13", check_python_version={"status": "fail", "detail": "3.9 (supported 3.10-3.14)"}),
    "python_3_15": prof(python="3.15.0", check_python_version={"status": "fail", "detail": "3.15 (supported 3.10-3.14)"}),
    "low_disk": prof(check_free_space={"status": "fail", "detail": "120 MB free (need 500)"}),
    "admin": prof(admin=True),
    "ports_busy": prof(check_port__dashboard={"status": "warn", "detail": "127.0.0.1:8501 in use"}),
    "mac_arm_untested": prof(os="Darwin", arch="arm64", check_os_arch={"status": "warn", "detail": "Darwin arm64 (untested platform)"}),
    "no_browser": prof(browser=False),
    "no_sqlite_module": prof(check_module__sqlite3={"status": "fail", "detail": "missing from this Python"}),
}
fx_dir = os.path.join(HERE, "fixtures"); os.makedirs(fx_dir, exist_ok=True)
R = {}
for k, f in cases.items():
    f["fixture"] = f.get("fixture", "") + " / case %s (FIXTURE)" % k
    json.dump(f, open(os.path.join(fx_dir, k + ".json"), "w"), indent=1)
    R[k] = CS.classify(f)
check("fixture windows_ok: smallest install is offline replay; dashboards supported", R["windows_ok"]["smallest_supported_install"] == "offline_replay" and R["windows_ok"]["tiers"]["local_dashboards"]["supported"])
check("fixture windows_ok: notes that the full Streamlit dashboard needs Streamlit", any("Streamlit" in n for n in R["windows_ok"]["tiers"]["local_dashboards"]["notes"]))
check("fixture python 3.9: nothing supported; says to install a supported Python for this user only",
      R["python_3_9"]["smallest_supported_install"] is None and "for this user only" in R["python_3_9"]["blockers"][0], R["python_3_9"]["blockers"])
check("fixture python 3.15: refused as outside 3.10-3.14", R["python_3_15"]["smallest_supported_install"] is None and "3.10-3.14" in R["python_3_15"]["blockers"][0])
check("fixture low disk: refused, and explains the install itself is under 1 MB but the floor is 500 MB",
      R["low_disk"]["smallest_supported_install"] is None and "under 1 MB" in R["low_disk"]["blockers"][0] and "500 MB" in R["low_disk"]["blockers"][0])
check("fixture admin: still supported, with a caution to use a standard user", R["admin"]["smallest_supported_install"] == "offline_replay" and any("standard user" in c for c in R["admin"]["cautions"]))
check("fixture ports busy: dashboards still listed, with a note about another port", R["ports_busy"]["tiers"]["local_dashboards"]["supported"] and any("another local port" in n for n in R["ports_busy"]["tiers"]["local_dashboards"]["notes"]))
check("fixture macOS arm64: reported as untested, not as supported", R["mac_arm_untested"]["smallest_supported_install"] is None and R["mac_arm_untested"]["tiers"]["offline_replay"]["possible_but_untested"])
check("fixture no browser: offline replay supported, dashboards not", R["no_browser"]["smallest_supported_install"] == "offline_replay" and not R["no_browser"]["tiers"]["local_dashboards"]["supported"])
check("fixture missing sqlite3: refused with the module named", R["no_sqlite_module"]["smallest_supported_install"] is None and any("sqlite3" in b for b in R["no_sqlite_module"]["blockers"]))
check("every result says no network was used and nothing was installed", all(r["network_used"] is False and r["installed_anything"] is False for r in R.values()))
fx = subprocess.run([sys.executable, "-I", os.path.join(HERE, "compat_scan.py"), "--installer", INST, "--facts", os.path.join(fx_dir, "python_3_9.json")], capture_output=True, text=True)
check("CLI on a fixture: exit 1 and the first fix is printed", fx.returncode == 1 and "Needs fixing: Python 3.9.13" in fx.stdout, fx.stdout[-300:])

if "--json" in sys.argv:
    json.dump({"results": RESULTS, "live": {k: live[k] for k in ("summary", "smallest_supported_install", "blockers", "cautions")}}, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)
n = sum(r["pass"] for r in RESULTS)
print("\nSUMMARY %d/%d PASS" % (n, len(RESULTS)))
sys.exit(0 if n == len(RESULTS) else 1)
