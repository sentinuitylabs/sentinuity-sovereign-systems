"""SL104 public offline model of the private Gold Path lifecycle.
No actual discovery, service control, market data, provider requests or trading.
All component states and time inputs are synthetic; no runtime authority is granted.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

INTERFACES = ("hub", "hive", "lattice", "terminal", "telemetry", "hive_feed")
SCOUTS = ("github", "arxiv", "codebase")
DURATIONS = (30, 60, 180, 360, 480, 720, 1440)
FIXTURE = {k: "READY" for k in INTERFACES + SCOUTS}

def plan(mode="FULL", available=None, selected=(), minutes=30, permission="observe", api_cap_usd=0):
    """Model selection only. Never interpret this plan as operational permission."""
    if mode not in ("FULL", "RESEARCH", "CUSTOM") or type(minutes) is not int or minutes not in DURATIONS:
        raise ValueError("unsupported mode or duration")
    if permission != "observe" or api_cap_usd != 0:
        raise ValueError("offline preview: observation illustration and zero spend only")
    available = FIXTURE if available is None else available
    keys = set(INTERFACES + SCOUTS)
    if set(selected) - keys or set(available) - keys:
        raise ValueError("unknown component")
    allowed = keys if mode == "FULL" else (keys - {"lattice", "codebase"} if mode == "RESEARCH" else set(selected))
    chosen = [k for k in INTERFACES + SCOUTS if k in allowed and available.get(k) in ("READY", "RUNNING")]
    return {"synthetic": True, "mode": mode, "markets": ["solana"], "permission": permission,
            "minutes": minutes, "api_cap_usd": 0, "interfaces": [k for k in INTERFACES if k in chosen],
            "scouts": [k for k in SCOUTS if k in chosen], "unavailable": sorted(allowed - set(chosen)),
            "live_trading": "PROHIBITED"}

def simulate(config, pressure_minutes=(), failed_components=(), stop_at=None):
    """Deterministic virtual-time session. No background process or network access."""
    # Revalidate the externally supplied plan rather than trusting claimed capabilities.
    if not isinstance(config, dict) or config.get("synthetic") is not True:
        raise ValueError("synthetic plan required")
    choices = config.get("interfaces", []) + config.get("scouts", [])
    validated = plan("CUSTOM", selected=choices, minutes=config.get("minutes"), permission=config.get("permission"), api_cap_usd=config.get("api_cap_usd"))
    if any(config.get(k) != validated[k] for k in ("interfaces", "scouts", "markets", "live_trading")):
        raise ValueError("invalid plan")
    duration = validated["minutes"]
    if stop_at is not None and (type(stop_at) is not int or not 0 <= stop_at <= duration):
        raise ValueError("invalid stop time")
    end = duration if stop_at is None else stop_at
    events = [{"minute": 0, "kind": "preview_start", "synthetic": True}]
    failed = set(failed_components)
    if failed - set(choices): raise ValueError("unknown failure component")
    for k in validated["interfaces"]:
        events.append({"minute": 0, "kind": "interface_model", "component": k, "state": "FAILED" if k in failed else "SIMULATED_READY"})
    for minute in range(5, end, 30):
        for k in validated["scouts"]:
            state = "YIELDED" if minute in pressure_minutes else ("FAILED" if k in failed else "SIMULATED_DUE")
            events.append({"minute": minute, "kind": "scout_model", "component": k, "state": state})
    events.append({"minute": end, "kind": "preview_end", "reason": "operator_stop" if end < duration else "duration_reached"})
    return {"synthetic": True, "outcome": "DEGRADED_PREVIEW" if failed or config.get("unavailable") else "PREVIEW_COMPLETE",
            "plan": config, "events": events, "positions": 0, "provider_calls": 0, "api_spend_usd": 0,
            "operational_qualification": False}

def export(report, directory):
    """Write a reproducible local demonstration report and hash manifest; never overwrite."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    payload = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    (directory / "PREVIEW_REPORT.json").write_bytes(payload)
    manifest = {"synthetic": True, "files": {"PREVIEW_REPORT.json": hashlib.sha256(payload).hexdigest()}}
    (directory / "MANIFEST.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    return directory

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    parser.add_argument("--minutes", type=int, default=30, choices=DURATIONS)
    parser.add_argument("--yield-at", type=int, action="append", default=[])
    args = parser.parse_args()
    result = simulate(plan(minutes=args.minutes), pressure_minutes=args.yield_at)
    export(result, args.out)
    print("OFFLINE SYNTHETIC PREVIEW COMPLETE — not an operational qualification")
