"""Privacy-scoped compatibility discovery. Reads only: OS identity, CPU, memory, the install location's free space,
Python version, service manager presence, local port availability and (Linux) the GNOME sleep setting. It never lists or
reads home folders, documents, browsers, other apps, wallets or credentials, and uploads nothing. Network only with consent."""
from __future__ import annotations
import os, platform, shutil, socket, subprocess, sys

PORTS = (8501, 8765, 8766, 8792)


def _port_free(p):
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try: s.bind(("127.0.0.1", p)); return True
    except OSError: return False
    finally: s.close()


def _meminfo(proc="/proc/meminfo"):
    try:
        with open(proc) as f: m = {l.split(":")[0]: int(l.split()[1]) for l in f if ":" in l}
        return {"total_mb": m.get("MemTotal", 0) // 1024, "available_mb": m.get("MemAvailable", 0) // 1024}
    except (OSError, ValueError): return {"total_mb": None, "available_mb": None}


def discover(install_root, consent_local=True, consent_network=False, run=subprocess.run):
    if not consent_local: raise PermissionError("local checks need the user's consent")
    sysname = platform.system(); out = []
    def add(k, v, src="operating system", ok=True): out.append({"check": k, "value": v, "source": src, "ok": ok})
    add("os", f"{sysname} {platform.release()}"); add("architecture", platform.machine()); add("logical_cores", os.cpu_count())
    if sysname == "Linux":
        mem = _meminfo(); add("memory_total_mb", mem["total_mb"]); add("memory_available_mb", mem["available_mb"], ok=(mem["available_mb"] or 0) >= 3072)
        add("service_manager", "systemd" if shutil.which("systemctl") else "none", ok=bool(shutil.which("systemctl")))
        try:
            r = run(["gsettings", "get", "org.gnome.settings-daemon.plugins.power", "sleep-inactive-ac-type"], capture_output=True, text=True, timeout=5)
            add("sleep_on_ac", r.stdout.strip() or "unknown", ok="nothing" in r.stdout)
        except (OSError, subprocess.TimeoutExpired): add("sleep_on_ac", "unknown", ok=False)
    else:
        add("memory_total_mb", None, "not implemented on this platform yet", ok=False)
    root = install_root
    while root and not os.path.exists(root): root = os.path.dirname(root)
    try: add("free_storage_gb", round(shutil.disk_usage(root or "/").free / 1e9, 1))
    except OSError: add("free_storage_gb", None, ok=False)
    add("python", platform.python_version(), ok=sys.version_info >= (3, 10))
    for p in PORTS: add(f"port_{p}_free", _port_free(p), "local bind test (127.0.0.1)", ok=_port_free(p))
    add("existing_installation", os.path.exists(os.path.join(install_root, "RELEASE_MANIFEST.json")) if install_root else False)
    add("network", "not checked (no consent)" if not consent_network else "checked by the providers stage", "user choice")
    return out
