"""Overnight observation support (SL101 R2). READ-ONLY towards the runtime. Fail closed.

prelaunch(): may the approved observation-only path start now?
  Any check that cannot be performed (missing app, timeout, unparseable output, failed process inspection, missing or
  malformed evidence) is UNKNOWN, and UNKNOWN blocks. It never acknowledges, reconciles, resets or starts anything.
record(): evidence capture bound to the real observation session (waits a bounded time for it to start, follows its
  approved deadline, collects a bounded final window, records interruptions and the terminal state). Never extends it.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

from . import continuity, events, gate

H = Path.home()
TELE = H / ".local/state/sentinuity-telemetry"
RS = H / ".local/state/sentinuity-research"
APP = H / ".local/lib/sentinuity-app"
TREE = H / "Sentinuity-Labs/trading-bot/r3_paper_run_SL67"
SPY = "/usr/bin/python3"
GATE_TIMEOUT_S = 420
# Configured systemd MemoryMax for the overnight units (kit/OVERNIGHT_10H.sh); maxima, not measured usage.
UNIT_CAPS_MB = {"lattice": 300, "evidence recorder": 200, "scouts (optional, <=1 h)": 300}
INVARIANTS = {
    "settle_deferred": ("Settlement deferred: fee evidence or the P&L report was missing; the reservation stays open.", "trade"),
    "stop_not_verified": ("Emergency-stop verification did not report NO_SURVIVORS.", "all"),
    "r3_units_listed": ("r3-* systemd units were still listed after the run.", "all"),
    "unresolved_exposure": ("At least one position was left open or without an executable price; no new run until reconciled.", "all"),
    "shutdown_unverified": ("Launcher evidence lacks NO_SURVIVORS + CLEAN_END.", "all"),
    "guard_died": ("The loss guard process stopped before the run ended, so the session ran part of its time without loss protection.", "all"),
    "admission_setting_changed": ("The admission setting changed during the run.", "trade"),
    "authority_verify_failed": ("Campaign authority verify failed after settle.", "trade"),
}


def _run(cmd, t=10):
    """(ok, stdout). ok=False when the command could not run, timed out or returned non-zero."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=t)
        return r.returncode == 0, r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return False, ""


def _sh(cmd, t=10):                                         # kept for callers that only need text
    return _run(cmd, t)[1]


def _jsonf(p):
    """('ok', obj) | ('missing', None) | ('malformed', None)."""
    p = Path(p)
    if not p.is_file(): return "missing", None
    try: return "ok", json.loads(p.read_text())
    except (OSError, ValueError): return "malformed", None


def _prov(p):
    p = Path(p)
    try: return {"path": str(p).replace(str(H), "~"), "mtime": p.stat().st_mtime, "sha256_16": hashlib.sha256(p.read_bytes()).hexdigest()[:16]}
    except OSError: return {"path": str(p).replace(str(H), "~"), "mtime": None, "sha256_16": None}


def _explain(code):
    m = re.match(r"settle_rc_(\d+)", code)
    if m: return (f"Settlement returned rc={m.group(1)}: the reservation stays OPEN (campaign BUSY); only an owner reconcile clears it.", "trade")
    return INVARIANTS.get(code, ("Unrecognised invariant code: read run.log before any launch.", "all"))


def _rec_id(r):
    if isinstance(r, dict):
        for k in ("position_id", "id", "paper_position_id", "pos_id"):
            if r.get(k) is not None: return str(r[k])
        return json.dumps(r, sort_keys=True)[:80]
    return str(r)


RECON_PROCEDURES = ("RECOVER_RUN.sh", "paper_position_recover.py", "approved_recovery")
RECON_CLOSED = {"CLOSED", "CLOSED_AT_EXECUTABLE_QUOTE", "CLOSED_UNPRICED_RECORDED", "SETTLED"}


def validate_reconciliation(run_dir: Path, outstanding: set, obj) -> list:
    """SL103 reconciliation-evidence contract v1. Returns the list of problems ([] = valid). Evidence must be tied to THIS
    run and THESE records; it never clears exposure by mere presence. Historical losses and unpriced records stay as reported.
      run_id                   equals this run (paper-obs-...)
      procedure                one of RECON_PROCEDURES (the owner-authorised recovery path)
      positions[]              one entry per outstanding record: position_id, state in RECON_CLOSED, recovery_result, evidence_sha256
      evidence{file: sha256}   files inside this run folder; every hash must match the file on disk now
      ledger_verify.ok         true (campaign ledger verified after recovery)
    """
    probs = []
    if not isinstance(obj, dict) or not obj: return ["not a JSON object"]
    rid = run_dir.name.replace("paper_obs_", "paper-obs-")
    if obj.get("run_id", obj.get("rid")) != rid: probs.append(f"run_id {obj.get('run_id', obj.get('rid'))!r} is not {rid!r}")
    if obj.get("procedure") not in RECON_PROCEDURES: probs.append(f"procedure {obj.get('procedure')!r} is not an approved recovery path")
    pos = obj.get("positions", obj.get("records"))
    if not isinstance(pos, list) or not pos: probs.append("no positions[] list")
    else:
        got = {}
        for r in pos:
            if not isinstance(r, dict) or r.get("position_id") is None: probs.append("position entry without position_id"); continue
            got[str(r["position_id"])] = r
            if str(r.get("state", "")).upper() not in RECON_CLOSED: probs.append(f"position {r['position_id']}: state {r.get('state')!r} is not closed")
            if not r.get("recovery_result"): probs.append(f"position {r['position_id']}: no recovery_result")
            if not re.fullmatch(r"[0-9a-f]{64}", str(r.get("evidence_sha256", ""))): probs.append(f"position {r['position_id']}: no evidence_sha256")
        missing = sorted(set(outstanding) - set(got))
        if missing: probs.append(f"outstanding record(s) not covered: {missing}")
    ev = obj.get("evidence")
    if not isinstance(ev, dict) or not ev: probs.append("no evidence{file: sha256} map")
    else:
        for name, h in ev.items():
            f = (run_dir / str(name)).resolve()
            if run_dir.resolve() not in f.parents: probs.append(f"evidence {name!r} is outside the run folder"); continue
            if not f.is_file(): probs.append(f"evidence file {name!r} missing"); continue
            if hashlib.sha256(f.read_bytes()).hexdigest() != str(h): probs.append(f"evidence file {name!r} hash does not match")
        ph = {str(r.get("evidence_sha256")) for r in (pos if isinstance(pos, list) else []) if isinstance(r, dict)}
        if ph and not ph <= {str(h) for h in ev.values()}: probs.append("a position's evidence_sha256 is not one of the evidence files")
    lv = obj.get("ledger_verify")
    if not (isinstance(lv, dict) and lv.get("ok") is True): probs.append("ledger_verify.ok is not true")
    return probs


def classify_exposure(run_dir: Path) -> dict:
    """Per-record classification from the run's own P&L reports. Missing/malformed evidence -> UNKNOWN (blocks)."""
    st_rec, rec = _jsonf(run_dir / "paper_pnl_after_recovery.json")
    st_p, pnl = _jsonf(run_dir / "paper_pnl.json")
    src = "paper_pnl_after_recovery.json" if st_rec == "ok" else ("paper_pnl.json" if st_p == "ok" else None)
    report = rec if st_rec == "ok" else pnl
    marker, reconciled = (run_dir / "UNRESOLVED_EXPOSURE").is_file(), (run_dir / "EXPOSURE_RECONCILED.json").is_file()
    st_rc, rc_obj = _jsonf(run_dir / "EXPOSURE_RECONCILED.json") if reconciled else ("missing", None)
    out = {"report": src, "report_status": {"paper_pnl.json": st_p, "paper_pnl_after_recovery.json": st_rec},
           "provenance": [_prov(run_dir / f) for f in ("paper_pnl.json", "paper_pnl_after_recovery.json", "UNRESOLVED_EXPOSURE", "EXPOSURE_RECONCILED.json") if (run_dir / f).exists()],
           "marker_unresolved": marker, "reconciliation_file": "absent" if not reconciled else "unchecked"}
    if report is None or not isinstance(report, dict):
        return {**out, "state": "UNKNOWN", "detail": f"no readable P&L report (paper_pnl.json {st_p}, after_recovery {st_rec}): exposure cannot be established"}
    ue, aw = report.get("unresolved_exposure"), report.get("positions_awaiting_executable_quotes")
    if ue is None and aw is None:
        return {**out, "state": "UNKNOWN", "detail": f"{src} has neither unresolved_exposure nor positions_awaiting_executable_quotes fields"}
    if not isinstance(ue or [], list) or not isinstance(aw or [], list):
        return {**out, "state": "UNKNOWN", "detail": f"{src}: exposure fields are not lists"}
    ue, aw = ue or [], aw or []
    ids_ue, ids_aw = {_rec_id(r) for r in ue}, {_rec_id(r) for r in aw}
    if reconciled:
        probs = ["unreadable or not JSON"] if st_rc != "ok" else validate_reconciliation(run_dir, ids_ue | ids_aw, rc_obj)
        out["reconciliation_file"] = "valid" if not probs else "invalid"; out["reconciliation_problems"] = probs[:12]
    recs = []
    for i in sorted(ids_ue | ids_aw):
        cls = ("DUPLICATE_IN_BOTH_LISTS (treated as OPEN)" if i in ids_ue and i in ids_aw else "OPEN_OR_UNRESOLVED" if i in ids_ue else "CLOSED_WITHOUT_VERIFIED_EXECUTABLE_PRICE")
        recs.append({"record": i[:60], "classification": cls})
    out.update(records=recs, list_counts={"unresolved_exposure": len(ue), "positions_awaiting_executable_quotes": len(aw)},
               distinct_records=len(recs), verified_round_trips=report.get("verified_round_trips"), session_positions=report.get("session_positions"))
    if (marker or recs) and out["reconciliation_file"] != "valid":
        why = ("; reconciliation evidence rejected: " + "; ".join(out.get("reconciliation_problems", [])[:4])) if out["reconciliation_file"] == "invalid" else ""
        return {**out, "state": "UNRECONCILED", "detail": f"{len(recs)} distinct record(s) ({len(ue)} unresolved, {len(aw)} awaiting executable quotes) and no valid EXPOSURE_RECONCILED.json{why}"}
    if recs and out["reconciliation_file"] == "valid":
        return {**out, "state": "RECONCILED", "detail": f"{len(recs)} record(s) covered by EXPOSURE_RECONCILED.json"}
    return {**out, "state": "CLEAR", "detail": f"{src}: both exposure lists present and empty; no marker"}


def last_trading_run():
    runs = sorted((d for d in glob.glob(str(H / "scratch/paper_obs_*")) if os.path.isdir(d)), key=os.path.getmtime)
    if not runs: return None
    d = Path(runs[-1]); out = {"dir": str(d).replace(str(H), "~"), "run_id": d.name.replace("paper_obs_", "paper-obs-")}
    inv = (d / "INVARIANTS_FAILED").read_text().split() if (d / "INVARIANTS_FAILED").is_file() else []
    out["invariants"] = [{"code": c, "meaning": _explain(c)[0], "blocks": _explain(c)[1]} for c in inv]
    for f in ("SAFETY_STOP", "UNRESOLVED_EXPOSURE", "EXPOSURE_RECONCILED.json", "SETTLE_FAILED", "STOP_NOT_VERIFIED", "OWNER_ACK.json"):
        out[f] = (d / f).is_file()
    try:
        end = [l for l in (d / "run.log").read_text(errors="replace").splitlines() if "APPROVED_RUN_END" in l]
        out["run_end_line"] = end[-1][-300:] if end else None
    except OSError: out["run_end_line"] = None
    out["exposure"] = classify_exposure(d)
    st, pnl = _jsonf(d / "paper_pnl_after_recovery.json")
    if st != "ok": st, pnl = _jsonf(d / "paper_pnl.json")
    keys = ("headline_executable_realised_pnl_usd", "realised_pnl_from_simulated_executable_fills_usd", "headline_realised_pnl_usd",
            "session_positions", "verified_round_trips", "fees_usd_total")
    out["executable_evidence"] = ({k: pnl.get(k, "FIELD_MISSING") for k in keys} if st == "ok" and isinstance(pnl, dict) else {"status": st.upper()})
    return out


def prelaunch(gate_runner=None) -> dict:
    rep = {"schema": "sentinuity.prelaunch/2", "at": time.time(), "mode": "market_observation (no positions)", "checks": []}
    def add(name, status, detail, **kw): rep["checks"].append({"check": name, "status": status, "detail": detail, **kw})
    ok_u, units = _run(["systemctl", "--user", "--no-legend", "--plain", "list-units", "--state=active", "r3-*"])
    ok_p, ps = _run(["ps", "-eo", "pid,args"])
    if not (ok_u and ok_p):
        add("no duplicate engine", "UNKNOWN", f"process inspection failed (systemctl ok={ok_u}, ps ok={ok_p}): cannot prove no engine is running")
    else:
        engines = [l for l in ps.splitlines() if "services.execution_engine" in l or "r3_paper_launcher" in l]
        sst, sess = _jsonf(RS / "session.json"); sess = sess or {}
        running = sess.get("state") == "RUNNING" and time.time() - float(sess.get("updated", 0)) < 4 * 3600
        add("no duplicate engine", "FAIL" if (units.strip() or engines or running) else "PASS",
            f"active r3 units: {units.strip() or 'none'}; engine processes: {len(engines)}; research session: {sess.get('state', 'no session file' if sst == 'missing' else sst)}")
    sst, snap = _jsonf(TELE / "snapshot.json"); pst, pub = _jsonf(TELE / "public_status.json")
    age = time.time() - float(snap.get("at", 0)) if sst == "ok" else None
    add("telemetry fresh", "PASS" if age is not None and age < 120 else "UNKNOWN", f"snapshot {sst}, age {None if age is None else round(age)} s", evidence=_prov(TELE / "snapshot.json"))
    ph = continuity.provider_health()
    add("provider health", {"INACTIVE_ENGINE": "PASS", "OK": "PASS", "CURRENT_THROTTLING": "FAIL"}.get(ph["state"], "UNKNOWN"), f"{ph['state']}: {ph['detail']}")
    lr = last_trading_run(); rep["last_trading_run"] = lr
    if lr:
        ex = lr["exposure"]
        add("exposure of the last run", {"CLEAR": "PASS", "RECONCILED": "PASS", "UNRECONCILED": "FAIL"}.get(ex["state"], "UNKNOWN"), f"{ex['state']}: {ex['detail']}",
            evidence=ex.get("provenance"))
        add("last run acknowledged in the app", "PASS" if lr["OWNER_ACK.json"] else "OWNER", "OWNER_ACK.json present" if lr["OWNER_ACK.json"] else
            "the app asks you to read and confirm the last report before the next session (your action, never automated)")
        alls = [i for i in lr["invariants"] if i["blocks"] == "all"]
        add("last run invariants", "INFO" if lr["invariants"] else "PASS", "; ".join(f"{i['code']}: {i['meaning']}" for i in lr["invariants"]) or "none")
        if any(i["code"] in ("stop_not_verified", "r3_units_listed", "shutdown_unverified", "guard_died") for i in alls):
            add("no survivors after the last run", "PASS" if ok_u and ok_p and not units.strip() and not [l for l in ps.splitlines() if "execution_engine" in l] else "UNKNOWN",
                "re-checked now: no r3 units and no engine processes" if ok_u and ok_p else "could not re-check processes")
    else:
        add("exposure of the last run", "PASS", "no trading run folders found")
    camp = (snap or {}).get("campaign") if sst == "ok" else None
    rep["accounting_views"] = {
        "engine_booked_simulated_pnl_usd": (pub or {}).get("paper_realised_pnl_usd", "FIELD_MISSING") if pst == "ok" else f"public_status {pst}",
        "campaign_accounting": ({k: camp.get(k, "FIELD_MISSING") for k in ("ceiling_usd", "cum_charged_usd", "allowance_left_usd", "open_reservation", "last_kinds")}
                                if isinstance(camp, dict) and camp.get("available", True) else {"status": "UNAVAILABLE in telemetry snapshot", "raw": camp}),
        "executable_quote_evidence": (lr or {}).get("executable_evidence"),
        "note": "Three different things: what the engine booked; what the campaign authority charged; what executable quotes support. null/missing is not zero."}
    gm_ok, gps = _run(["ps", "-eo", "args"]); cr_ok, cron = _run(["crontab", "-l"]); uf_ok, uf = _run(["systemctl", "--user", "list-unit-files", "--no-legend"])
    hits = [n for n, ok, txt in (("process", gm_ok, gps), ("crontab", True, cron), ("user unit", uf_ok, uf))
            if ok and re.search(r"wallet_scout|gmgn_wallet_roster|gmgn", txt or "")]
    if (TREE / "services" / "wallet_scout.py").exists() or (TREE / "services" / "gmgn_wallet_roster_refresh.py").exists(): hits.append("active tree file")
    add("legacy GMGN web collector absent", "FAIL" if hits else ("PASS" if gm_ok and uf_ok else "UNKNOWN"),
        ("found: " + ", ".join(hits)) if hits else ("no process, cron entry, user unit or active-tree file" if gm_ok and uf_ok else "inspection incomplete"))
    mem = continuity.pressure(); avail = mem["mem_available_mb"]; caps = sum(UNIT_CAPS_MB.values())
    add("memory headroom", "PASS" if avail >= 3072 + caps else ("WARN" if avail >= 3072 else "FAIL"),
        f"{avail} MB available; launch gate needs 3072 MB; Foundry overnight units are capped at {caps} MB in total "
        f"({', '.join(f'{k} {v}' for k, v in UNIT_CAPS_MB.items())}) - configured maxima, measured usage is shown by OVERNIGHT_10H.sh")
    sl_ok, sleep = _run(["gsettings", "get", "org.gnome.settings-daemon.plugins.power", "sleep-inactive-ac-type"])
    add("no suspend on AC power", "PASS" if sl_ok and "nothing" in sleep else ("INFO" if not sl_ok else "WARN"),
        f"GNOME sleep-inactive-ac-type={sleep.strip() or 'unreadable'}; the keep-awake gate G11 is checked by the app gates")
    g = (gate_runner or _app_gates)()
    rep["app_gates_observe"] = g
    if g["status"] == "ok":
        refused = [l for l in g["lines"] if l.startswith("REFUSE")]
        add("app launch gates (observe)", "PASS" if g["ok"] and not refused else "FAIL", "; ".join(g["words"]) or ("all observe gates pass" if g["ok"] else "refused"),
            g10=any(l.startswith("REFUSE G10") for l in refused))
    else:
        add("app launch gates (observe)", "UNKNOWN", f"could not obtain the app's gate result: {g['status']}")
    st = [c["status"] for c in rep["checks"]]
    rep["verdict"] = "BLOCKED" if ("FAIL" in st or "UNKNOWN" in st) else ("READY_AFTER_OWNER_STEPS" if "OWNER" in st else "READY")
    rep["blocking"] = [f"{c['check']}: {c['detail']}" for c in rep["checks"] if c["status"] in ("FAIL", "UNKNOWN")]
    return rep


def _app_gates():
    if not (APP / "sentinuity_core.py").is_file(): return {"status": "SL100 app not found at ~/.local/lib/sentinuity-app"}
    code = ("import sys,json;sys.path.insert(0,sys.argv[1]);import sentinuity_core as c;ok,w,out=c.research_gates('observe');"
            "print(json.dumps({'ok':ok,'words':w,'lines':[l for l in out.splitlines() if l.startswith(('PASS','REFUSE'))]}))")
    ok, raw = _run([SPY, "-I", "-c", code, str(APP)], GATE_TIMEOUT_S)
    if not raw.strip(): return {"status": "gate check produced no output (timeout or error)"}
    try:
        g = json.loads(raw.strip().splitlines()[-1])
        if not isinstance(g, dict) or not isinstance(g.get("lines"), list) or "ok" not in g: return {"status": "malformed gate output"}
        if not g["lines"]: return {"status": "gate output contained no PASS/REFUSE lines"}
        return {"status": "ok", **g}
    except ValueError:
        return {"status": "unparseable gate output"}


def record(hours: float, interval_s=600, out_root=None, wait_start_s=2700, final_window_s=900, sleep=time.sleep, now=time.time):
    """Bound to the observation session: wait <= wait_start_s for a market_observation session started after this call,
    then sample until the session ENDS or its approved `until` + final_window_s, whichever first. Never longer than
    wait_start_s + hours*3600 + final_window_s."""
    t0 = now(); hard_stop = t0 + wait_start_s + hours * 3600 + final_window_s
    d = Path(out_root or gate.STATE / "overnight") / time.strftime("%Y%m%dT%H%M%S"); d.mkdir(parents=True, exist_ok=True)
    job = continuity.Job("overnight-evidence"); job.acquire()
    summ = {"bound_session": None, "samples": 0, "interruptions": [], "terminal_state": None}
    try:
        sess = None
        while now() < t0 + wait_start_s:
            st, s = _jsonf(RS / "session.json")
            if st == "ok" and s.get("mode") == "market_observation" and s.get("state") == "RUNNING" and float(s.get("started", 0)) >= t0 - 300:
                sess = s; break
            job.checkpoint(phase="waiting_for_observation_session", heartbeat_note="no session yet"); sleep(min(30, interval_s))
        if sess is None:
            summ["terminal_state"] = "NO_OBSERVATION_SESSION_STARTED_WITHIN_WAIT"; return summ
        until = float(sess.get("until") or 0) or (float(sess["started"]) + hours * 3600)
        stop_at = min(until + final_window_s, hard_stop)
        summ["bound_session"] = {"started": sess.get("started"), "until": until, "segment_sec": sess.get("segment_sec")}
        active = 0
        while now() < stop_at:
            st, s = _jsonf(RS / "session.json"); s = s or {}
            pst, pub = _jsonf(TELE / "public_status.json"); pub = pub or {}
            ph = continuity.provider_health(); pr = continuity.pressure()
            rec = {"at": now(), "session_state": s.get("state"), "segments": len(s.get("segments") or []), "end_reason": s.get("end_reason"),
                   "run_active": pub.get("run_active"), "positions_opened_reported": pub.get("paper_positions_opened"),
                   "provider": {k: ph.get(k) for k in ("state", "recent_429_5min", "health_age_s")}, "mem_available_mb": pr["mem_available_mb"],
                   "yield_reasons": pr["reasons"]}
            rec["sha256"] = hashlib.sha256(json.dumps(rec, sort_keys=True, default=str).encode()).hexdigest()
            with open(d / "evidence.jsonl", "a") as f: f.write(json.dumps(rec, default=str) + "\n")
            summ["samples"] += 1; active += bool(pub.get("run_active"))
            if s.get("state") == "RUNNING" and not pub.get("run_active"): summ["interruptions"].append({"at": rec["at"], "what": "session RUNNING but engine not active (segment boundary or failure)"})
            events.emit("telemetry>foundry", "evidence_sample", f"sample {summ['samples']} session={s.get('state')} active={pub.get('run_active')}")
            job.checkpoint(phase="recording", samples=summ["samples"], out=str(d))
            if s.get("state") == "ENDED":
                summ["terminal_state"] = f"SESSION_ENDED: {s.get('end_reason')}"; break
            sleep(max(1, min(interval_s, stop_at - now())))
        else:
            summ["terminal_state"] = summ["terminal_state"] or "RECORDER_DEADLINE (session end not observed within the final window)"
        summ["samples_engine_active"] = active
        summ["observed_duration_s"] = round(now() - float(sess["started"]), 1)
        return summ
    finally:
        summ.update(ended_at=now(), evidence=str(d / "evidence.jsonl"), session_final=_jsonf(RS / "session.json")[1],
                    note="Observation evidence from files only; no database read; positions are expected to stay at zero in observation mode.")
        (d / "OVERNIGHT_SUMMARY.json").write_text(json.dumps(summ, indent=1, default=str))
        job.finish(summary=str(d / "OVERNIGHT_SUMMARY.json"), terminal_state=summ["terminal_state"])
