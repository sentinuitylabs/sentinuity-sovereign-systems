"""Rule-set format and validation. A rule set is data (JSON), never code.

Validation fails closed: unknown keys, missing keys, unknown features or operators, wrong types and
out-of-range values are all rejected with a plain-English reason.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

FEATURES = {
    "price": "last synthetic price",
    "ret_1": "one-bar return (fraction)",
    "momentum_5": "return over the last 5 bars (fraction)",
    "momentum_20": "return over the last 20 bars (fraction)",
    "volatility_20": "standard deviation of one-bar returns over 20 bars",
    "volume_z_20": "volume z-score against the last 20 bars",
    "liquidity_usd": "synthetic pool liquidity in USD",
    "quote_age_s": "age of the quote in seconds when the bar closed",
}
OPS = {">", ">=", "<", "<=", "==", "!="}
TOP_KEYS = {"schema", "id", "version", "author", "licence", "hypothesis", "falsification", "dataset",
            "entry", "exit", "sizing", "costs", "max_open_positions", "notes"}
REQUIRED = TOP_KEYS - {"notes"}
EXIT_KEYS = {"take_profit_pct": (0.1, 500.0), "stop_loss_pct": (0.1, 100.0), "max_hold_bars": (1, 10000)}
COST_KEYS = {"fee_bps": (0.0, 1000.0), "slippage_bps": (0.0, 2000.0)}
SIZING_KEYS = {"paper_units_per_trade": (1.0, 1_000_000.0)}
DATASETS = {"synthetic-v1"}
SCHEMA_ID = "sentinuity.research-commons.ruleset/1"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,63}$")
VER_RE = re.compile(r"^\d+\.\d+\.\d+$")


class RuleSetError(ValueError):
    pass


def _num(v, lo, hi, where):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise RuleSetError(f"{where} must be a number")
    if not (lo <= v <= hi):
        raise RuleSetError(f"{where} must be between {lo} and {hi} (got {v})")


def _condition(c, where, depth=0):
    if not isinstance(c, dict):
        raise RuleSetError(f"{where} must be an object")
    if set(c) in ({"all"}, {"any"}):
        if depth >= 2:
            raise RuleSetError(f"{where}: groups may be nested at most two levels deep")
        items = next(iter(c.values()))
        if not isinstance(items, list) or not 1 <= len(items) <= 12:
            raise RuleSetError(f"{where}: a group needs a list of 1 to 12 conditions")
        for i, it in enumerate(items):
            _condition(it, f"{where}.{next(iter(c))}[{i}]", depth + 1)
        return
    if set(c) != {"feature", "op", "value"}:
        raise RuleSetError(f"{where}: a condition has exactly the keys feature, op and value")
    if c["feature"] not in FEATURES:
        raise RuleSetError(f"{where}: unknown feature {c['feature']!r}; available: {', '.join(sorted(FEATURES))}")
    if c["op"] not in OPS:
        raise RuleSetError(f"{where}: unknown operator {c['op']!r}")
    _num(c["value"], -1e12, 1e12, f"{where}.value")


def _section(obj, spec, where):
    if not isinstance(obj, dict):
        raise RuleSetError(f"{where} must be an object")
    extra, missing = set(obj) - set(spec), set(spec) - set(obj)
    if extra: raise RuleSetError(f"{where}: unknown keys {sorted(extra)}")
    if missing: raise RuleSetError(f"{where}: missing keys {sorted(missing)}")
    for k, (lo, hi) in spec.items():
        _num(obj[k], lo, hi, f"{where}.{k}")


def validate(rs: dict) -> dict:
    if not isinstance(rs, dict):
        raise RuleSetError("a rule set must be a JSON object")
    extra, missing = set(rs) - TOP_KEYS, REQUIRED - set(rs)
    if extra: raise RuleSetError(f"unknown top-level keys {sorted(extra)}")
    if missing: raise RuleSetError(f"missing top-level keys {sorted(missing)}")
    if rs["schema"] != SCHEMA_ID: raise RuleSetError(f"schema must be {SCHEMA_ID!r}")
    if not isinstance(rs["id"], str) or not ID_RE.match(rs["id"]): raise RuleSetError("id: lowercase letters, digits and hyphens, 3-64 chars")
    if not isinstance(rs["version"], str) or not VER_RE.match(rs["version"]): raise RuleSetError("version must look like 1.0.0")
    for k in ("author", "licence", "hypothesis", "falsification"):
        if not isinstance(rs[k], str) or not rs[k].strip() or len(rs[k]) > 2000:
            raise RuleSetError(f"{k} must be a non-empty string (max 2000 chars)")
    if rs["licence"] != "Apache-2.0": raise RuleSetError("licence must be Apache-2.0 (the repository licence)")
    if rs["dataset"] not in DATASETS: raise RuleSetError(f"dataset must be one of {sorted(DATASETS)}")
    _condition(rs["entry"], "entry")
    _section(rs["exit"], EXIT_KEYS, "exit")
    _section(rs["costs"], COST_KEYS, "costs")
    _section(rs["sizing"], SIZING_KEYS, "sizing")
    if rs["max_open_positions"] != 1: raise RuleSetError("max_open_positions must be 1 in this version (one simulated position per market)")
    if "notes" in rs and (not isinstance(rs["notes"], str) or len(rs["notes"]) > 4000): raise RuleSetError("notes must be a string (max 4000 chars)")
    return rs


def load(path) -> tuple[dict, str]:
    p = Path(path)
    if p.suffix != ".json":
        raise RuleSetError("rule sets are JSON files (.json); code is not accepted as a rule set")
    raw = p.read_bytes()
    if len(raw) > 64_000:
        raise RuleSetError("rule set file is larger than 64 KB")
    try:
        rs = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise RuleSetError(f"not valid UTF-8 JSON: {e}") from None
    validate(rs)
    canon = json.dumps(rs, sort_keys=True, separators=(",", ":")).encode()
    return rs, hashlib.sha256(canon).hexdigest()
