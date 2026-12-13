#!/usr/bin/env python3
"""hive_feed.py - SL103: feeds Hive Ops R1 with REAL state transitions read from existing evidence files. PAPER ONLY.

Reads only: ~/.local/state/sentinuity-research/session.json, ~/.local/state/sentinuity-foundry/jobs/*.json, and
`systemctl --user is-active sentinuity-research-session` (for heartbeats). Writes only: the Hive R1 event ledger (through
hive.add, which validates every label) and its own cursor. Never opens an engine database, never reads logs or secrets,
never starts, stops or changes anything. No file -> no event: missing evidence stays missing (UNINSTRUMENTED in Hive).
Events carry ingestion time (Hive's contract); the original epoch is kept inside the opaque reference.

  python3 -I hive_feed.py [--hive-dir DIR] [--dry-run]
"""
import argparse, glob, importlib.util, json, os, re, subprocess, sys, time
from pathlib import Path

H = Path.home()
SESSION = H / ".local/state/sentinuity-research/session.json"
JOBS = H / ".local/state/sentinuity-foundry/jobs"
CURSOR = H / ".local/state/sentinuity-hive-feed/cursor.json"
HEARTBEAT_EVERY = 120
OK_ENDS = ("time_reached", "finished", "owner_stop")


def slug(s, n=60):
    s = re.sub(r"[^A-Za-z0-9_.:-]+", "_", str(s)).strip("_.:-") or "none"
    return s[:n]


def load_json(p):
    try:
        with open(p) as f: d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError): return None


def research_unit_active():
    try:
        r = subprocess.run(["systemctl", "--user", "is-active", "sentinuity-research-session"], capture_output=True, text=True, timeout=10)
        return r.stdout.strip() in ("active", "activating")
    except (OSError, subprocess.TimeoutExpired): return False


def plan(cur, now, session, jobs, unit_active):
    """Pure function: (events to emit, new cursor). Each event = dict(task, actor, kind, state, category, ref)."""
    ev, cur = [], dict(cur or {}); seen = set(cur.get("seen", []))
    def emit(key, **e):
        if key in seen: return
        seen.add(key); ev.append(e)
    if session and session.get("started"):
        task = f"research_{int(float(session['started']))}"; mode = slug(session.get("mode", "unknown"), 24)
        emit(f"{task}:start", task=task, actor="research_session", kind="state", state="working", category="research", ref=f"{mode}_started")
        for seg in session.get("segments") or []:
            if not isinstance(seg, dict): continue
            rid = slug(seg.get("run_id", "segment"), 48)
            emit(f"{task}:seg:{rid}", task=task, actor="research_session", kind="evidence", state="working", category="research",
                 ref=f"{rid}_rc{slug(seg.get('rc'), 4)}_sv{1 if seg.get('stop_verified') else 0}")
        if session.get("state") == "ENDED":
            why = str(session.get("end_reason") or "unknown")
            emit(f"{task}:end", task=task, actor="research_session", kind="state", state="done" if why.split()[0] in OK_ENDS else "failed",
                 category="research", ref=f"end_{slug(why, 70)}")
        elif session.get("state") == "RUNNING" and unit_active and now - float(session.get("updated") or 0) < 900 \
                and now - cur.get("hb", {}).get(task, 0) >= HEARTBEAT_EVERY:
            ev.append(dict(task=task, actor="research_session", kind="heartbeat", state="working", category="research", ref="session_unit_active"))
            cur.setdefault("hb", {})[task] = now
    for j in jobs:
        jid = slug(j.get("job_id", "job"), 30); st = j.get("status"); task = f"foundry_{jid}_{int(float(j.get('started_at') or 0))}"
        if st in ("RUNNING", "DONE", "RECOVERED_ORPHAN", "ORPHANED"):
            emit(f"{task}:start", task=task, actor="foundry", kind="state", state="working", category="research", ref=f"{jid}_started")
        if st == "DONE":
            emit(f"{task}:end", task=task, actor="foundry", kind="state", state="done", category="research", ref=f"{slug(j.get('terminal_state') or 'done', 70)}")
        elif st == "ORPHANED":
            emit(f"{task}:orphan", task=task, actor="foundry", kind="state", state="failed", category="research", ref="process_gone_without_finish")
    cur["seen"] = sorted(seen)[-5000:]
    return ev, cur


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--hive-dir", default=str(H / "scratch/hive_ops_r1_run")); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(); now = time.time()
    spec = importlib.util.spec_from_file_location("hive", Path(a.hive_dir) / "hive.py"); hive = importlib.util.module_from_spec(spec); spec.loader.exec_module(hive)
    jobs = [d for d in (load_json(p) for p in sorted(glob.glob(str(JOBS / "*.json")))) if d]
    ev, cur = plan(load_json(CURSOR), now, load_json(SESSION), jobs, research_unit_active())
    for e in ev:
        if a.dry_run: print(json.dumps(e)); continue
        hive.add(Path(a.hive_dir) / "state" / "events.sqlite3", e["task"], e["actor"], e["kind"], e["state"], e["category"], e["ref"])
    if not a.dry_run:
        CURSOR.parent.mkdir(parents=True, exist_ok=True, mode=0o700); t = CURSOR.with_suffix(".tmp"); t.write_text(json.dumps(cur)); os.replace(t, CURSOR)
    print(f"hive_feed: {len(ev)} event(s){' (dry run)' if a.dry_run else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
