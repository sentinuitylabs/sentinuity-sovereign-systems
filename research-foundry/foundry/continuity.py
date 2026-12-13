"""Launch Continuity for research capabilities: discovery, supervised jobs with checkpoints, duplicate prevention,
orphan recovery, and yielding to the operational engine under pressure. Read-only towards the trading runtime.

States: INSTALLED, HEALTHY, OPERATIONAL, WAITING, BLOCKED, DEGRADED, UNAVAILABLE.
The supervisor never starts, stops or reconfigures the engine, campaigns, budgets or loss controls.
"""
from __future__ import annotations

import fcntl
import json
import os
import shutil
import time
from pathlib import Path

from . import gate

STATES = ("INSTALLED", "HEALTHY", "OPERATIONAL", "WAITING", "BLOCKED", "DEGRADED", "UNAVAILABLE")
H = Path.home()
RUN_GLOBS = ("scratch/research_obs_*", "scratch/paper_obs_*")   # SL100 run dirs; research_watch.py writes <run>/research_health.json every 15 s
HEALTH_FRESH_S = 90; SNAPSHOT_FRESH_S = 120
TELEMETRY_SNAPSHOT = H / ".local" / "state" / "sentinuity-telemetry" / "snapshot.json"
LIMITS = {"min_mem_available_mb": 1500, "max_mem_psi_avg10": 10.0, "max_cpu_psi_avg10": 40.0, "max_io_psi_avg10": 30.0,
          "max_load_per_cpu": 1.5, "min_disk_free_gb": 20}


def _read(p, default=""):
    try: return Path(p).read_text()
    except OSError: return default


def provider_health(now=None, home=None) -> dict:
    """Current vs historical provider throttling. Telemetry's logs.http_429_lines is a cumulative count over the last
    256 KiB of the newest run folder's logs (historical), so it is never used to decide. Only research_watch's
    provider_429_last_5min / provider_state, from a fresh research_health.json of the run that is active now, can
    establish current throttling."""
    now = now or time.time(); h = Path(home) if home else H
    snap_p = h / ".local/state/sentinuity-telemetry/snapshot.json"
    try:
        snap = json.loads(snap_p.read_text()); snap_age = now - float(snap.get("at", 0))
    except (OSError, ValueError): snap, snap_age = None, None
    hist = int((((snap or {}).get("logs") or {}).get("http_429_lines")) or 0)
    out = {"historical_429_lines_in_latest_run_logs": hist, "snapshot_age_s": None if snap_age is None else round(snap_age),
           "qualification": bool(snap and snap.get("data_class") == "QUALIFICATION_IN_PROGRESS")}
    if snap is None or snap_age is None or snap_age > SNAPSHOT_FRESH_S:
        return {**out, "state": "UNKNOWN", "engine_active": None, "detail": "telemetry snapshot missing or stale: engine state unknown"}
    active = bool((snap.get("runtime") or {}).get("active"))
    runs = sorted((d for g in RUN_GLOBS for d in h.glob(g) if d.is_dir()), key=lambda d: d.stat().st_mtime)
    hp = runs[-1] / "research_health.json" if runs else None
    hh, hage = None, None
    if hp and hp.is_file():
        try: hh = json.loads(hp.read_text()); hage = now - float(hh.get("at", hp.stat().st_mtime))
        except (OSError, ValueError): hh = None
    out.update(engine_active=active, health_file=str(hp).replace(str(h), "~") if hp else None, health_age_s=None if hage is None else round(hage))
    if not active:
        return {**out, "state": "INACTIVE_ENGINE", "detail": f"engine not running; {hist} historical 429 line(s) in the last run's logs are not current pressure"}
    if hh is None or hage is None or hage > HEALTH_FRESH_S:
        return {**out, "state": "UNKNOWN_WHILE_ENGINE_ACTIVE", "detail": "engine active but no fresh research_health.json for the current run"}
    last5 = hh.get("provider_429_last_5min")
    if not isinstance(last5, (int, float)) or last5 < 0:
        return {**out, "state": "UNKNOWN_WHILE_ENGINE_ACTIVE", "detail": f"invalid recent-window value {last5!r} (counter reset or rotation)"}
    st = hh.get("provider_state")
    if st in ("THROTTLED", "STRAINED"):
        return {**out, "state": "CURRENT_THROTTLING", "recent_429_5min": last5, "detail": f"{st}: {last5} x HTTP 429 in the last 5 min"}
    return {**out, "state": "OK", "recent_429_5min": last5, "detail": f"{last5} x HTTP 429 in the last 5 min (provider OK)"}


def pressure(limits=None, proc="/proc", disk_path=None, home=None) -> dict:
    lim = dict(LIMITS, **(limits or {})); reasons = []
    mem = {l.split(":")[0]: l.split()[1] for l in _read(f"{proc}/meminfo").splitlines() if ":" in l}
    avail_mb = int(mem.get("MemAvailable", "0")) / 1024
    if avail_mb and avail_mb < lim["min_mem_available_mb"]: reasons.append(f"memory available {avail_mb:.0f} MB")
    for kind, key in (("memory", "max_mem_psi_avg10"), ("cpu", "max_cpu_psi_avg10"), ("io", "max_io_psi_avg10")):
        line = _read(f"{proc}/pressure/{kind}").splitlines()[:1]
        if line:
            avg10 = float(dict(kv.split("=") for kv in line[0].split()[1:]).get("avg10", 0))
            if avg10 > lim[key]: reasons.append(f"{kind} pressure avg10={avg10}")
    la = _read(f"{proc}/loadavg").split()
    if la and float(la[0]) / (os.cpu_count() or 1) > lim["max_load_per_cpu"]: reasons.append(f"load {la[0]}")
    try:
        free_gb = shutil.disk_usage(disk_path or H).free / 1e9
        if free_gb < lim["min_disk_free_gb"]: reasons.append(f"disk free {free_gb:.1f} GB")
    except OSError: pass
    ph = provider_health(home=home)
    if ph["state"] in ("CURRENT_THROTTLING", "UNKNOWN_WHILE_ENGINE_ACTIVE", "UNKNOWN"): reasons.append(f"provider {ph['state']}: {ph['detail']}")
    if ph.get("qualification"): reasons.append("SL92 qualification in progress")
    st, sf = int(mem.get("SwapTotal", "0")), int(mem.get("SwapFree", "0"))
    swap_pct = round(100.0 * (st - sf) / st, 1) if st else 0.0
    return {"yield": bool(reasons), "reasons": reasons, "mem_available_mb": round(avail_mb), "swap_used_pct": swap_pct, "provider": ph}


class Yielder:
    """Pass as yield_fn to long jobs: blocks while the engine needs the machine; aborts (checkpoint first) after max_wait."""
    def __init__(self, max_wait_s=1800, poll_s=15, limits=None, on_wait=None):
        self.max_wait_s, self.poll_s, self.limits, self.on_wait, self.waited = max_wait_s, poll_s, limits, on_wait, 0.0

    def __call__(self):
        t0 = time.time()
        while True:
            p = pressure(self.limits)
            if not p["yield"]: return
            if self.on_wait: self.on_wait(p)
            if time.time() - t0 > self.max_wait_s: raise TimeoutError("yielded too long to the operational engine: " + "; ".join(p["reasons"]))
            time.sleep(self.poll_s); self.waited += self.poll_s


class Job:
    """Durable job: one lock per job id (no duplicates), JSON checkpoint, orphan detection by pid liveness."""
    def __init__(self, job_id, state_dir=None):
        self.dir = Path(state_dir or gate.STATE) / "jobs"; self.dir.mkdir(parents=True, exist_ok=True)
        self.id = job_id; self.lock_p = self.dir / f"{job_id}.lock"; self.ck_p = self.dir / f"{job_id}.json"; self._fh = None

    def acquire(self):
        self._fh = open(self.lock_p, "a+")
        try: fcntl.flock(self._fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self._fh.close(); self._fh = None
            raise RuntimeError(f"job {self.id} is already running (duplicate prevented)")
        ck = self.load()
        if ck.get("status") == "RUNNING" and ck.get("pid") != os.getpid():
            ck["status"] = "RECOVERED_ORPHAN"; ck["recovered_at"] = time.time()
        ck.update({"pid": os.getpid(), "status": "RUNNING", "started_at": ck.get("started_at", time.time()), "heartbeat": time.time()})
        self.save(ck); return ck

    def load(self):
        try: return json.loads(self.ck_p.read_text())
        except (OSError, ValueError): return {"job_id": self.id}

    def save(self, ck):
        tmp = self.ck_p.with_suffix(".tmp"); tmp.write_text(json.dumps(ck, indent=1)); os.replace(tmp, self.ck_p)

    def checkpoint(self, **kw):
        ck = self.load(); ck.update(kw); ck["heartbeat"] = time.time(); self.save(ck)

    def finish(self, status="DONE", **kw):
        self.checkpoint(status=status, finished_at=time.time(), **kw)
        if self._fh: fcntl.flock(self._fh, fcntl.LOCK_UN); self._fh.close(); self._fh = None


def jobs(state_dir=None):
    d = Path(state_dir or gate.STATE) / "jobs"; out = []
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        try: ck = json.loads(p.read_text())
        except ValueError: continue
        alive = False
        if ck.get("pid"):
            try: os.kill(int(ck["pid"]), 0); alive = True
            except (OSError, ValueError): alive = False
        if ck.get("status") == "RUNNING" and not alive: ck["status"] = "ORPHANED"
        out.append(ck)
    return out


def item(key, name, state, detail, group):
    assert state in STATES
    return {"key": key, "name": name, "state": state, "detail": detail, "group": group}


def discover(state_dir=None, data_root=None, campaigns_dir=None, sl100_capabilities=None) -> dict:
    """Research capability discovery (adds to SL100 capabilities.py; never replaces its trading statuses)."""
    items = []
    reg, by_id = gate._load()
    for ds in reg["datasets"]:
        if ds.get("priority") not in ("first", "hold", "after_noncommercial_assessment", "bias_study"): continue
        d = gate.decide(ds["id"], "experiment_campaign" if ds["id"] != "DS-005" else "internal_research", state=state_dir)
        st = "OPERATIONAL" if d.allowed else ("BLOCKED" if any(w in d.reasons[0] for w in ("hold", "denied")) else "WAITING")
        items.append(item(f"data.{ds['id']}", f"Dataset {ds['id']} ({ds['repo_id']})", st, "; ".join(d.reasons)[:200], "datasets"))
    root = Path(data_root or gate.DATA_ROOT)
    stores = sorted(root.glob("norm/*/INGEST_MANIFEST.json")) if root.is_dir() else []
    items.append(item("res.ingest", "Historical evidence store", "OPERATIONAL" if stores else "INSTALLED",
                      f"{len(stores)} ingested file(s)" if stores else "no approved dataset ingested yet", "research"))
    cdir = Path(campaigns_dir or (Path(state_dir or gate.STATE) / "campaigns"))
    results = sorted(cdir.glob("*/RESULT_*.json")) if cdir.is_dir() else []
    items.append(item("res.arena", "Parallel Strategy Arena", "OPERATIONAL" if results else "INSTALLED",
                      f"{len(results)} campaign result(s)" if results else "installed; first real-data campaign waits for an approved dataset", "research"))
    js = jobs(state_dir)
    bad = [j for j in js if j.get("status") in ("ORPHANED", "FAILED")]
    items.append(item("res.jobs", "Research jobs", "DEGRADED" if bad else ("OPERATIONAL" if any(j.get("status") == "RUNNING" for j in js) else "HEALTHY"),
                      f"{len(js)} job(s); {len(bad)} need attention", "research"))
    sc = Path(state_dir or gate.STATE) / "scouts" / "runs.jsonl"
    items.append(item("res.scouts", "Research scouts", "OPERATIONAL" if sc.is_file() else "INSTALLED",
                      f"last run {time.ctime(sc.stat().st_mtime)}" if sc.is_file() else "no scout run yet", "research"))
    p = pressure()
    items.append(item("sys.pressure", "Machine headroom for research", "WAITING" if p["yield"] else "HEALTHY",
                      "; ".join(p["reasons"]) or f"{p['mem_available_mb']} MB available", "system"))
    out = {"at": time.time(), "items": items, "note": "Research capabilities only; trading statuses come from SL100 capabilities.py unchanged."}
    if sl100_capabilities: out["sl100"] = sl100_capabilities
    return out
