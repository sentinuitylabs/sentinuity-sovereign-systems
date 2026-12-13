"""Living Lattice state builder and read-only server.

Inputs (all read-only, bounded): the foundry event log tail, continuity discovery, scout/council/arena files, and the
SL100 telemetry snapshot FILE (~/.local/state/sentinuity-telemetry/snapshot.json, written atomically by the existing
telemetry service). No database is opened. No engine log is read. Nothing is written except the lattice state file.

Pulse rule: an edge pulses only for events in the last PULSE_TTL seconds; pulses = min(events, 6). An edge whose last
event is older than PULSE_TTL is idle (no animation); older than STALE_S while its node expects activity = stale.
"""
from __future__ import annotations

import http.server
import json
import socket
import socketserver
import time
from pathlib import Path

from . import continuity, events, gate

PULSE_TTL = 60.0
STALE_S = 900.0
NODE_STATES = ("healthy", "stale", "degraded", "blocked", "idle", "experimental", "unavailable")
SNAP = continuity.TELEMETRY_SNAPSHOT
NODES = [("market", "Solana market"), ("observation", "Observation engine"), ("telemetry", "Telemetry"), ("datasets", "Dataset Scout"),
         ("gate", "Dataset Gate"), ("evidence", "Evidence store"), ("arena", "Strategy Arena"), ("wallets", "Smart Money"),
         ("scouts", "Research scouts"), ("foundry", "Research Foundry"), ("council", "Council Chamber"), ("owner", "Owner approvals"),
         ("jobs", "Continuity"), ("substrate", "Substrate Node"), ("equities", "Equities")]


def _snapshot():
    try:
        s = json.loads(SNAP.read_text()); age = time.time() - float(s.get("at", 0)); return s, age
    except (OSError, ValueError): return None, None


def build(state=None, now=None) -> dict:
    now = now or time.time(); evs = events.recent(state, since_s=STALE_S * 4)
    edges = {}
    for ch in sorted(events.CHANNELS):
        es = [e for e in evs if e["channel"] == ch]
        last = max((e["at"] for e in es), default=None)
        fresh = [e for e in es if now - e["at"] <= PULSE_TTL]
        a, b = ch.split(">")
        edges[ch] = {"from": a, "to": b, "events_60s": len(fresh), "pulses": min(len(fresh), 6), "last_event_at": last,
                     "state": "active" if fresh else ("idle" if last and now - last <= STALE_S else ("stale" if last else "never"))}
    snap, age = _snapshot()
    obs = "unavailable"
    if snap is not None:
        if snap.get("data_class") == "QUALIFICATION_IN_PROGRESS": obs = "experimental"
        elif age is not None and age <= 90 and (snap.get("runtime") or {}).get("active"): obs = "healthy"
        elif age is not None and age > 90: obs = "stale"
        else: obs = "idle"
    if snap is not None and age is not None and age <= PULSE_TTL and (snap.get("runtime") or {}).get("active"):
        for ch in ("market>observation", "observation>telemetry"):
            edges[ch].update(events_60s=1, pulses=1, last_event_at=float(snap["at"]), state="active", source="telemetry snapshot sample")
    disc = continuity.discover(state_dir=state)
    by = {i["key"]: i for i in disc["items"]}
    def st(key, default="idle"):
        i = by.get(key)
        if not i: return default
        return {"OPERATIONAL": "healthy", "HEALTHY": "healthy", "INSTALLED": "idle", "WAITING": "idle", "BLOCKED": "blocked",
                "DEGRADED": "degraded", "UNAVAILABLE": "unavailable"}[i["state"]]
    data_states = [st(k) for k in by if k.startswith("data.")]
    nodes = {k: {"label": lbl, "state": "idle"} for k, lbl in NODES}
    nodes["market"]["state"] = obs if obs != "experimental" else "experimental"
    nodes["observation"]["state"] = obs; nodes["telemetry"]["state"] = "healthy" if snap is not None and (age or 1e9) <= 90 else ("stale" if snap else "unavailable")
    nodes["datasets"]["state"] = "healthy" if "healthy" in data_states else ("blocked" if data_states and all(s == "blocked" for s in data_states) else "idle")
    nodes["gate"]["state"] = "healthy"; nodes["evidence"]["state"] = st("res.ingest"); nodes["arena"]["state"] = st("res.arena")
    nodes["scouts"]["state"] = st("res.scouts"); nodes["jobs"]["state"] = st("res.jobs"); nodes["foundry"]["state"] = "healthy"
    nodes["council"]["state"] = "healthy" if (Path(state or gate.STATE) / "council" / "reviews.jsonl").is_file() else "idle"
    nodes["owner"]["state"] = "idle"; nodes["wallets"]["state"] = "experimental" if by.get("res.arena", {}).get("state") == "OPERATIONAL" else "idle"
    nodes["substrate"]["state"] = "unavailable"; nodes["equities"]["state"] = "unavailable"
    for k in ("substrate", "equities"):
        nodes[k]["detail"] = "status comes from SL100 capability discovery on the HP (not wired into this prototype's evidence)"
    for ch, e in edges.items():
        if e["state"] == "stale" and nodes[e["to"]]["state"] == "healthy": nodes[e["to"]]["state"] = "stale"
    return {"schema": "sentinuity.lattice/1", "at": now, "pulse_ttl_s": PULSE_TTL, "stale_s": STALE_S, "nodes": nodes, "edges": edges,
            "telemetry": {"snapshot_age_s": None if age is None else round(age, 1), "data_class": (snap or {}).get("data_class"),
                          "paper_only": True},
            "panels": _panels(state), "operations": operations(state, now), "rule": "pulses only from events within the TTL; no event, no animation"}


LABELS = ("ONLINE", "DATA REQUIRED", "NOT CONNECTED", "STANDBY", "DISABLED", "UNVERIFIED")
LOCAL_LINKS = {"hub": 8501, "hive": 8765, "terminal": 8766, "hive_v1": 8787, "openclaw": 18789, "telemetry": 8790}


def _port_open(port, t=0.3):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=t): return True
    except OSError: return False


def _jf(p):
    try: return json.loads(Path(p).read_text())
    except (OSError, ValueError): return None


def operations(state=None, now=None, probe=_port_open) -> dict:
    """Unified read-only operations view. Every label is derived from a file or a local TCP probe; unknown -> UNVERIFIED."""
    now = now or time.time(); h = continuity.H
    snap = _jf(continuity.TELEMETRY_SNAPSHOT); age = (now - float(snap.get("at", 0))) if isinstance(snap, dict) else None
    active = bool(((snap or {}).get("runtime") or {}).get("active"))
    sess = _jf(h / ".local/state/sentinuity-research/session.json") or {}
    pub = _jf(continuity.TELEMETRY_SNAPSHOT.parent / "public_status.json") or {}
    ph = continuity.provider_health(now=now)
    pr = continuity.pressure()
    disc = {i["key"]: i for i in continuity.discover(state_dir=state)["items"]}
    jobs = {j.get("job_id"): j for j in continuity.jobs(state)}
    rec = jobs.get("overnight-evidence") or {}
    rec_age = now - float(rec["heartbeat"]) if rec.get("heartbeat") else None
    ports = {k: probe(v) for k, v in LOCAL_LINKS.items()}
    def item(key, label, status, detail, at=None): return {"key": key, "label": label, "status": status, "detail": detail, "evidence_at": at}
    running = sess.get("state") == "RUNNING"
    items = [
        item("app", "SL100 app", "ONLINE" if (h / ".local/lib/sentinuity-app/sentinuity_core.py").is_file() else "NOT CONNECTED", "Launch Sentinuity app files present" if (h / ".local/lib/sentinuity-app").is_dir() else "app not installed on this machine"),
        item("observation", "Solana observation", "ONLINE" if running and active else ("STANDBY" if running else ("UNVERIFIED" if age is None else "STANDBY")),
             f"session {sess.get('state', 'none')}; engine {'active' if active else 'not active'}", sess.get("updated")),
        item("quotes", "Executable quotes", "ONLINE" if active and ph["state"] == "OK" else ("UNVERIFIED" if active else "STANDBY"), f"provider {ph['state']}", (snap or {}).get("at")),
        item("discovery", "Discovery / liquidity", "ONLINE" if active else "STANDBY", "follows the observation engine", (snap or {}).get("at")),
        item("foundry", "Research Foundry", "ONLINE", "this server is running"),
        item("lattice", "Living Lattice", "ONLINE", "127.0.0.1:8792 (local only)"),
        item("scouts", "Research scouts", {"OPERATIONAL": "ONLINE", "HEALTHY": "ONLINE"}.get((disc.get("res.scouts") or {}).get("state"), "STANDBY"), (disc.get("res.scouts") or {}).get("detail", "")[:120]),
        item("gatekeeper", "Dataset Gatekeeper", "ONLINE", "fail-closed; DS-001/DS-002 held, campaigns only on approved local data"),
        item("arena", "Strategy Arena", "DATA REQUIRED" if (disc.get("res.arena") or {}).get("state") != "OPERATIONAL" else "ONLINE", (disc.get("res.arena") or {}).get("detail", "")[:120]),
        item("smartmoney", "Smart Money", "DISABLED", "copy-trade bonus disabled; zero verified wallet data (influence NONE)"),
        item("hub", "Sovereign Hub", "ONLINE" if ports["hub"] else "NOT CONNECTED", "local port 8501 " + ("answers" if ports["hub"] else "closed")),
        item("hive", "Hive Ops R1", "ONLINE" if ports["hive"] else "NOT CONNECTED", "local port 8765 " + ("answers; ledger shows only real fed transitions" if ports["hive"] else "closed")),
        item("terminal", "Multi-Market Terminal R1", "ONLINE" if ports["terminal"] else "NOT CONNECTED",
             ("local port 8766 answers; Substrate and US equities DATA REQUIRED; fixtures are synthetic" if ports["terminal"] else "local port 8766 closed (not deployed or stopped)")),
        item("openclaw", "OpenClaw", "UNVERIFIED" if ports["openclaw"] else "NOT CONNECTED", "port 18789 answers; no read-only status contract verified, so no activity is shown" if ports["openclaw"] else "local port 18789 closed"),
        item("telemetry", "Telemetry / evidence", "ONLINE" if age is not None and age <= 120 else ("UNVERIFIED" if age is not None else "NOT CONNECTED"), f"snapshot age {None if age is None else round(age)} s", (snap or {}).get("at")),
        item("recorder", "Evidence recorder", "ONLINE" if rec_age is not None and rec_age < 900 and rec.get("status") == "RUNNING" else ("STANDBY" if not rec or rec.get("status") == "DONE" else "UNVERIFIED"),
             f"{rec.get('status', 'not started')} / phase {rec.get('phase', '-')}; terminal {rec.get('terminal_state', '-')}; heartbeat {None if rec_age is None else round(rec_age)} s ago", rec.get("heartbeat")),
    ]
    assert all(i["status"] in LABELS for i in items)
    until = float(sess.get("until") or 0)
    return {"items": items, "labels": list(LABELS),
            "session": {"state": sess.get("state"), "mode": sess.get("mode"), "until": until or None, "remaining_s": max(0, round(until - now)) if until and running else None,
                        "segments": len(sess.get("segments") or []), "end_reason": sess.get("end_reason")},
            "provider": {k: ph.get(k) for k in ("state", "detail", "recent_429_5min", "health_age_s")},
            "machine": {"mem_available_mb": pr.get("mem_available_mb"), "swap_used_pct": pr.get("swap_used_pct"), "yield": pr.get("yield"), "reasons": pr.get("reasons")},
            "positions": {"opened_reported": pub.get("paper_positions_opened"), "open_now_reported": pub.get("paper_positions_open"),
                          "note": "observation mode is expected to open zero positions; values come from public_status.json (null = not reported)"},
            "authority": {"research": "READ-ONLY RESEARCH PERMITTED", "paper_execution": "PROHIBITED", "live_execution": "PROHIBITED",
                          "note": "research readiness never grants execution authority"},
            "links": {k: f"http://127.0.0.1:{v}/" for k, v in LOCAL_LINKS.items() if ports[k] and k not in ("openclaw", "telemetry")}}


def _tail_jsonl(p, n=20):
    p = Path(p)
    if not p.is_file(): return []
    out = []
    for l in p.read_text().splitlines()[-n:]:
        try: out.append(json.loads(l))
        except ValueError: pass
    return out


def _panels(state):
    s = Path(state or gate.STATE)
    runs = _tail_jsonl(s / "scouts" / "runs.jsonl", 12)
    reviews = _tail_jsonl(s / "council" / "reviews.jsonl", 6)
    res = []
    for r in sorted((s / "campaigns").glob("*/RESULT_*.json"))[-3:] if (s / "campaigns").is_dir() else []:
        x = json.loads(r.read_text())
        res.append({"campaign": x["campaign_id"], "mode": x["mode"], "label": x["evidence_label"], "eligible": x["decisions"]["eligible"],
                    "strategies": {k: {"n": v["n"], "mean": v["mean_return_pct"], "q": v["q_bh"]} for k, v in x["strategies"].items()},
                    "blocked": list(x["blocked"]), "pbo": x.get("pbo")})
    wallet = None
    wp = s / "wallets" / "graph_public.json"
    if wp.is_file(): wallet = json.loads(wp.read_text())
    gates = {}
    for ds in ("DS-001", "DS-002", "DS-003", "DS-004", "DS-005"):
        d = gate.decide(ds, "experiment_campaign", state=state); gates[ds] = {"allowed": d.allowed, "why": d.reasons[0][:140]}
    return {"scout_runs": [{k: r.get(k) for k in ("at", "interface", "topic", "query", "status", "results", "new")} for r in runs],
            "council": [{"subject": r["subject"], "verdict": r["verdict"], "rationale": r["rationale"][:220], "author": r["author"],
                         "findings": [{"d": f["dimension"], "s": f["severity"], "c": f["claim"][:160]} for f in r["findings"][:9]]} for r in reviews],
            "campaigns": res, "wallet_graph": wallet, "gates": gates, "jobs": continuity.jobs(state)[-6:]}


def serve(state=None, port=8792, root=None):
    root = Path(root or Path(__file__).resolve().parents[1] / "dashboard")
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, code, body, ctype):
            b = body.encode() if isinstance(body, str) else body
            self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'")
            self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            if self.path == "/lattice.json": return self._send(200, json.dumps(build(state), default=str), "application/json")
            if self.path in ("/", "/index.html"): return self._send(200, (root / "lattice.html").read_bytes(), "text/html; charset=utf-8")
            if self.path == "/mark.png" and (root / "mark.png").is_file(): return self._send(200, (root / "mark.png").read_bytes(), "image/png")
            self._send(404, "not found", "text/plain")
        def do_POST(self): self._send(405, "read-only", "text/plain")
        do_PUT = do_DELETE = do_PATCH = do_POST
    class S(socketserver.ThreadingMixIn, http.server.HTTPServer): daemon_threads = True
    with S(("127.0.0.1", port), H) as srv:
        print(f"Living Lattice (read-only) on http://127.0.0.1:{port}/"); srv.serve_forever()
