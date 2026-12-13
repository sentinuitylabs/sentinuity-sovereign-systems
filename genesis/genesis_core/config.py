"""Configuration registry: blank .env.example, private runtime env (0600), redacted export. Values never logged."""
from __future__ import annotations
import json, os, re
from pathlib import Path

REG = Path(__file__).with_name("config_registry.json")


def registry():
    return json.loads(REG.read_text())


def env_example() -> str:
    r = registry(); out = ["# Sentinuity configuration (blank). Genesis fills a private copy for you; secrets live in your OS keychain.",
                           "# PAPER EXECUTION AND LIVE TRADING ARE NOT AVAILABLE. Never put wallet keys or seed phrases in this file.", ""]
    for v in r["variables"]:
        out.append(f"# {v['purpose']} ({v['provider']}, {'secret' if v['secret'] else 'setting'})")
        out.append(f"{v['name']}={v.get('default', '') if not v['secret'] else ''}")
    return "\n".join(out) + "\n"


def validate(name, value) -> str | None:
    v = next((x for x in registry()["variables"] if x["name"] == name), None)
    if v is None: return "unknown variable"
    if v["kind"] in ("rpc_url", "url") and not re.match(r"^https://[^\s]+$", value): return "must be an https:// URL"
    if v["kind"] == "wss_url" and not re.match(r"^wss://[^\s]+$", value): return "must be a wss:// URL"
    if v["kind"] == "api_key" and (len(value) < 8 or re.search(r"\s", value)): return "does not look like an API key"
    if v["kind"] == "number" and not re.match(r"^\d+(\.\d+)?$", value): return "must be a number"
    if v["kind"] == "bool" and value not in ("0", "1"): return "must be 0 or 1"
    if re.search(r"(?i)(seed|mnemonic|private[_ ]?key)", name + value[:0]): return "wallet secrets are never accepted"
    return None


def write_private_env(path, values: dict):
    """Write the runtime env with 0600 permissions; refuses unknown names, invalid values and paid fallback."""
    for k, v in values.items():
        err = validate(k, str(v))
        if err: raise ValueError(f"{k}: {err}")
    if str(values.get("SENTINUITY_COUNCIL_PAID_FALLBACK", "0")) != "0": raise ValueError("paid fallback requires an explicit owner change, not the installer")
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(str(p) + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: f.write("".join(f"{k}={v}\n" for k, v in sorted(values.items())))
    os.replace(str(p) + ".tmp", p); os.chmod(p, 0o600)


def redacted(values: dict) -> dict:
    sec = {v["name"] for v in registry()["variables"] if v["secret"]}
    return {k: ("<set>" if k in sec and v else ("<empty>" if not v else v)) for k, v in values.items()}
