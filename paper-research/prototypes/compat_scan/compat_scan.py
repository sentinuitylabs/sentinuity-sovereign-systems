"""Sentinuity Labs local compatibility scan (PROTOTYPE R5, 6 Dec 2026). Local only: no network, nothing installed.

    python3 -I compat_scan.py --installer <3_installer dir> [--root <install root>] [--json out.json]
    python3 -I compat_scan.py --installer <dir> --facts fixture.json          # classify a recorded machine profile

It reuses the private installer's own preflight (same supported range, same checks) and explains, in plain words, the
smallest install this machine supports and why. It never installs, never opens a network connection and never asks for
a key. Connected paper is always reported as not available from this build, with the reason.
"""
from __future__ import annotations

import argparse, importlib.util, json, os, platform, shutil, sys

VERSION = "COMPAT_SCAN_PROTOTYPE_R5_20261206"
# Measured on 6 Dec 2026 (Linux x86_64, Python 3.13.18): install of the 0.3.0-private payload, then the offline replay.
MEASURED = {"payload_mb": 0.17, "on_disk_after_replay_mb": 0.4, "peak_memory_mb": 20.1, "seconds": 0.2,
            "measured_on": "Linux x86_64, Python 3.13.18, 6 Dec 2026", "windows_measured": False}

TIERS = [
    ("offline_replay", "Offline replay and review",
     "Installs the private payload in your user folder and replays the recorded sessions offline. No keys, no network, no trading."),
    ("local_dashboards", "Local dashboards",
     "Adds the World Engine, Observer and Strategy Lab pages on this computer only (127.0.0.1)."),
    ("connected_paper", "Connected paper",
     "Paper trading against live quotes."),
]
CONNECTED_PAPER_BLOCKERS = ["this build ships no trading engine yet (a signer-free engine payload is still to come)",
                            "no clean Windows x64 standard-user run has been recorded for this build"]


def load_installer(path):
    spec = importlib.util.spec_from_file_location("sentinuity_setup_scan", os.path.join(path, "sentinuity_setup.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def is_admin() -> bool:
    try:
        if os.name == "nt":
            import ctypes
            return ctypes.windll.shell32.IsUserAnAdmin() != 0
        return os.geteuid() == 0
    except Exception:
        return False


def find_browser() -> str | None:
    for name in ("msedge", "chrome", "google-chrome", "chromium", "firefox", "microsoft-edge"):
        p = shutil.which(name)
        if p:
            return p
    if os.name == "nt":
        for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
            if os.path.isfile(p):
                return p
    return None


def collect(S, root) -> dict:
    """Facts about this computer, gathered locally through the installer's preflight."""
    pf = S.preflight(root)
    checks = {c["check"]: {"status": c["status"], "detail": c["detail"]} for c in pf["checks"]}
    return {"python": platform.python_version(), "os": platform.system(), "arch": platform.machine(), "admin": is_admin(),
            "browser": bool(find_browser()), "checks": checks, "supported_python": [list(x) for x in S.SUPPORTED_PY],
            "min_free_mb": S.MIN_FREE_MB, "ports": dict(S.PORTS)}


def classify(f: dict) -> dict:
    c = f["checks"]
    st = lambda k: (c.get(k) or {}).get("status")
    blockers, cautions = [], []
    if st("python_version") == "fail":
        lo, hi = f["supported_python"]
        blockers.append("Python %s is outside the supported %d.%d-%d.%d. Install a supported Python for this user only (no administrator rights needed)."
                        % (f["python"], lo[0], lo[1], hi[0], hi[1]))
    for k in sorted(c):
        if k.startswith("module:") and st(k) == "fail":
            blockers.append("This Python is missing the '%s' module. Use a full python.org build." % k.split(":", 1)[1])
    if st("sqlite_version") == "fail":
        blockers.append("SQLite %s is too old (3.31 or newer is needed)." % c["sqlite_version"]["detail"])
    if st("install_location") == "fail":
        blockers.append("The install folder cannot be written: %s" % c["install_location"]["detail"])
    if st("free_space") == "fail":
        blockers.append("Not enough free space: %s. The install itself uses under 1 MB (measured), but the installer keeps a %d MB floor for sessions and backups."
                        % (c["free_space"]["detail"], f["min_free_mb"]))
    if st("os_arch") == "warn":
        cautions.append("%s %s has not been tested. Windows x64 and Linux x86_64 have." % (f["os"], f["arch"]))
    if f.get("admin"):
        cautions.append("You are running as an administrator. Install and run as a standard user; nothing here needs administrator rights.")
    tiers = {}
    base_ok = not blockers
    tiers["offline_replay"] = {"supported": base_ok and st("os_arch") != "warn", "possible_but_untested": base_ok and st("os_arch") == "warn",
                               "why": blockers or (["untested platform"] if st("os_arch") == "warn" else ["all required checks passed"])}
    dash_notes = []
    busy = [k.split(":", 1)[1] for k in c if k.startswith("port:") and st(k) == "warn"]
    if busy:
        dash_notes.append("Port(s) in use for: %s. The dashboards will need another local port." % ", ".join(busy))
    if not f.get("browser"):
        dash_notes.append("No browser was found; the dashboards are web pages, so one is needed to view them.")
    if st("optional:streamlit") not in ("pass",):
        dash_notes.append("Streamlit is not installed: the World, Observer and Strategy Lab pages work, the full Streamlit dashboard does not.")
    tiers["local_dashboards"] = {"supported": tiers["offline_replay"]["supported"] and bool(f.get("browser")), "notes": dash_notes}
    tiers["connected_paper"] = {"supported": False, "why": CONNECTED_PAPER_BLOCKERS}
    if tiers["offline_replay"]["supported"]:
        smallest = "offline_replay"
        sentence = ("This computer supports the smallest install: offline replay and review. It needs a supported Python, about 1 MB of disk "
                    "(measured: %.1f MB after a replay) within the installer's %d MB free-space floor, about %d MB of memory while replaying "
                    "(measured), no keys and no network." % (MEASURED["on_disk_after_replay_mb"], f["min_free_mb"], round(MEASURED["peak_memory_mb"])))
    elif tiers["offline_replay"]["possible_but_untested"]:
        smallest = None
        sentence = "The checks pass, but %s %s is untested, so no install is listed as supported here." % (f["os"], f["arch"])
    else:
        smallest = None
        sentence = "No install is supported on this computer yet. Fix the first item below, then scan again."
    return {"version": VERSION, "smallest_supported_install": smallest, "summary": sentence, "blockers": blockers, "cautions": cautions,
            "tiers": {k: dict(v, title=t, what=w) for (k, t, w), v in ((x, tiers[x[0]]) for x in TIERS)},
            "measured_footprint": MEASURED, "network_used": False, "installed_anything": False}


def render_text(r: dict) -> str:
    lines = ["Sentinuity Labs compatibility scan (local only, nothing installed)", "", r["summary"], ""]
    for item in r["blockers"]:
        lines.append("  Needs fixing: " + item)
    for item in r["cautions"]:
        lines.append("  Note: " + item)
    lines.append("")
    for key, t in r["tiers"].items():
        mark = "yes" if t["supported"] else ("untested" if t.get("possible_but_untested") else "no")
        lines.append("  %-26s %s" % (t["title"], mark))
        for n in t.get("notes", []):
            lines.append("      " + n)
        if key == "connected_paper":
            for w in t["why"]:
                lines.append("      not available from this build: " + w)
    lines.append("")
    lines.append("  Footprint measured on %s; not yet measured on Windows." % r["measured_footprint"]["measured_on"])
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--installer", required=True); ap.add_argument("--root"); ap.add_argument("--facts"); ap.add_argument("--json")
    a = ap.parse_args(argv)
    S = load_installer(a.installer)
    facts = json.load(open(a.facts, encoding="utf-8")) if a.facts else collect(S, a.root or S.default_root())
    r = classify(facts)
    r["facts"] = facts
    if a.json:
        json.dump(r, open(a.json, "w", encoding="utf-8"), indent=1)
    print(render_text(r))
    return 0 if r["smallest_supported_install"] else 1


if __name__ == "__main__":
    sys.exit(main())
