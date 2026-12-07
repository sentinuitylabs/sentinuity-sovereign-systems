"""
SENTINUITY - D57S1A exit-quote integrity gate (PAPER only).

D57S1A_EXIT_QUOTE_GATE_20261205 (owner t447u / t448u, option A)

Shared by price_router (exit-authoritative paper readers) and execution_engine
(mark_tape continuity writer) so the quote gate and the tape verdict use ONE
anchor rule.

P4 findings (D57S1 #13) addressed here:
  * the cached/fresh paper exit readers ignored mark_tape quarantine and
    reserve coverage;
  * the continuity anchor (latest NON-quarantined row only) was sticky: once
    the anchor was an 'unknown'-provenance entry mark, every later exact-size
    Jupiter quote was QUARANTINED_SOURCE_TRANSITION (unknown->pool_quote)
    forever, even though the price was continuous.

Rules (no threshold, slippage, fallback order, headroom or stop value changes):
  1. A quote whose own upstream tick is recorded QUARANTINED_* in mark_tape has
     no exit authority (EXEC_QUOTE_QUARANTINED).
  2. A new observation is judged on its own merits with the same
     mark_provenance.evaluate_mark the writer uses, against a NON-sticky anchor:
       - provenance 'unknown' on the anchor is "no information", not a source
         transition;
       - two exact-size router-executable quotes (Jupiter / pump-curve exact,
         same position, same raw amount) are one representation family;
       - a newer exact-route row that is corroborated (a distinct exact-route
         observation agrees within 15%) re-bases the anchor, so a genuine move
         cannot stay quarantined after a fresh route confirms it.
  3. Reserve coverage: a quote must prove it pays the full position
     (raw_amount, quote_out_raw > 0, 0 < min_out_raw <= quote_out_raw) and, when
     it carries reserve fields, reserve_bounded is False and coverage >=
     PUMP_EXEC_WITNESS_MIN_COVERAGE_BPS (default 9900, unchanged).
  4. Stale (> PAPER_EXECUTABLE_QUOTE_MAX_AGE_SEC, default 10 s) is rejected.
  Tape read errors keep the pre-existing behaviour (fail-open, tagged) so a DB
  hiccup can never remove stop authority.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from typing import Any, Dict, Optional, Tuple

log = logging.getLogger(__name__)

EXACT_FAMILIES = ("jupiter-full-position", "pump-curve-exact-full-position")
CORROBORATE_TOL = 0.15
_LIVE_STATES = ("UNCONFIRMED", "TRUSTED", "RUNNER_CONFIRMED")


def _f(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float(d)


def family_of(q: Any) -> str:
    """Exact-route family of a router quote dict ('' if not exact-route)."""
    if not isinstance(q, dict):
        return ""
    s = " ".join(str(q.get(k) or "") for k in
                 ("qualified_source", "source", "provider_identity", "raw_source")).lower()
    if "pump-curve-exact" in s or "pump_curve_exact" in s:
        return "pump-curve-exact-full-position"
    if "jupiter" in s or "metis" in s:
        return "jupiter-full-position"
    return ""


def provider_of(q: Any) -> str:
    fam = family_of(q)
    return {"pump-curve-exact-full-position": "pump_curve_exact",
            "jupiter-full-position": "jupiter"}.get(fam, "")


def tick_id(q: Any) -> str:
    if not isinstance(q, dict):
        return ""
    t = str(q.get("upstream_tick_id") or "")
    if t:
        return t
    slot = int(_f(q.get("context_slot")))
    if slot <= 0:
        return ""
    return "%s:%d:%s:%s:%s" % (provider_of(q) or "q", slot, q.get("raw_amount") or "",
                               q.get("quote_out_raw") or "", q.get("min_out_raw") or "")


def label_live_exact(q: Any) -> Any:
    """Give a fresh exact-size liquidation result the same provenance labels a
    cached Layer-C row carries (it previously reached mark_tape as 'unknown')."""
    if not isinstance(q, dict):
        return q
    fam = family_of(q)
    if not fam:
        return q
    out = dict(q)
    prov = provider_of(q)
    if str(out.get("qualified_source") or "none") in ("", "none", "unknown"):
        out["qualified_source"] = fam
    if str(out.get("raw_source") or "unknown") in ("", "unknown", "none"):
        out["raw_source"] = prov
    if str(out.get("nominal_source") or "none") in ("", "none", "unknown"):
        out["nominal_source"] = prov
    if str(out.get("source_subtype") or "unknown") in ("", "unknown"):
        out["source_subtype"] = "router_executable"
    if str(out.get("precision_class") or "unknown") in ("", "unknown"):
        out["precision_class"] = "exact_route"
    if not out.get("provider_identity"):
        out["provider_identity"] = prov
    if not out.get("upstream_tick_id"):
        t = tick_id(out)
        if t:
            out["upstream_tick_id"] = t
    return out


# ----------------------------------------------------------------- anchor ----
def continuity_anchor(conn, position_id: int, mint: Optional[str], *,
                      current_subtype: str = "", current_tick: str = "",
                      current_price: float = 0.0) -> Optional[Tuple[float, str, str, str]]:
    """(price, raw_source, source_subtype, precision_class) or None.

    Legacy anchor = latest non-quarantined row (execution_engine.py:2148 before
    D57S1A). Re-based to the newest exact-route row when that row is newer and
    corroborated by a distinct exact-route observation within 15% (either the
    row before it, or the current candidate)."""
    pid = int(position_id)
    legacy = conn.execute(
        "SELECT price, raw_source, source_subtype, precision_class, ts FROM mark_tape "
        "WHERE position_id=? AND COALESCE(mint,'')=COALESCE(?, '') "
        "AND integrity_state IN ('UNCONFIRMED','TRUSTED','RUNNER_CONFIRMED') "
        "AND COALESCE(price,0)>0 ORDER BY ts DESC LIMIT 1",
        (pid, mint)).fetchone()
    newest = conn.execute(
        "SELECT price, raw_source, source_subtype, precision_class, ts, "
        "COALESCE(upstream_tick_id,''), COALESCE(qualified_source,''), COALESCE(integrity_state,'') "
        "FROM mark_tape WHERE position_id=? AND COALESCE(mint,'')=COALESCE(?, '') "
        "AND COALESCE(price,0)>0 ORDER BY ts DESC LIMIT 2",
        (pid, mint)).fetchall()
    anchor = tuple(legacy[:4]) if legacy else None
    if newest:
        r = newest[0]
        r_exact = str(r[6]) in EXACT_FAMILIES or str(r[2]) == "router_executable"
        newer = (legacy is None) or _f(r[4]) > _f(legacy[4])
        if r_exact and newer and str(r[7]) not in _LIVE_STATES:
            rp = _f(r[0])
            corroborated = False
            if (current_subtype == "router_executable" and current_price > 0 and rp > 0
                    and current_tick and current_tick != str(r[5])
                    and abs(current_price / rp - 1.0) <= CORROBORATE_TOL):
                corroborated = True
            if not corroborated and len(newest) > 1:
                p = newest[1]
                p_exact = str(p[6]) in EXACT_FAMILIES or str(p[2]) == "router_executable"
                if (p_exact and _f(p[0]) > 0 and rp > 0 and str(p[5]) and str(p[5]) != str(r[5])
                        and abs(rp / _f(p[0]) - 1.0) <= CORROBORATE_TOL):
                    corroborated = True
            if corroborated:
                anchor = tuple(r[:4])
    return anchor


def normalize_prev_raw(prev_raw, prev_subtype, cur_subtype, cur_raw):
    """'unknown' provenance is no information; two exact-route quotes are one family."""
    if prev_raw is None:
        return None
    s = str(prev_raw or "").strip().lower()
    if s in ("", "unknown", "none"):
        return None
    if cur_subtype == "router_executable" and str(prev_subtype or "") == "router_executable":
        return cur_raw
    return prev_raw


def verdict_for(conn, position_id: int, mint: Optional[str], *, price: float,
                raw_source: str, subtype: str, tick: str) -> Dict[str, Any]:
    from services.mark_provenance import evaluate_mark
    a = continuity_anchor(conn, position_id, mint, current_subtype=subtype,
                          current_tick=tick, current_price=price)
    prev_px = _f(a[0]) if a and a[0] else None
    prev_raw = normalize_prev_raw(a[1] if a else None, a[2] if a else None, subtype, raw_source)
    return evaluate_mark(price=float(price), prev_trusted_price=prev_px,
                         raw_source=raw_source, prev_raw_source=prev_raw)


# ------------------------------------------------------------------- gate ----
def coverage_ok(q: Dict[str, Any]) -> Tuple[bool, str]:
    try:
        if q.get("reserve_bounded") is True:
            return False, "reserve_bounded"
        cov = q.get("reserve_coverage_bps")
        min_cov = int(float(os.getenv("PUMP_EXEC_WITNESS_MIN_COVERAGE_BPS", "9900")))
        if cov is not None and int(cov) < min_cov:
            return False, "coverage_bps=%s<%d" % (cov, min_cov)
        raw = int(str(q.get("raw_amount") or "0"))
        out = int(str(q.get("quote_out_raw") or "0"))
        mn = int(str(q.get("min_out_raw") or "0"))
        if raw <= 0 or out <= 0 or mn <= 0 or mn > out:
            return False, "payout_unproven raw=%s out=%s min=%s" % (raw, out, mn)
        return True, ""
    except Exception as exc:
        return False, "coverage_unreadable:%s" % type(exc).__name__


def _held(q, warning, detail=""):
    out = dict(q)
    out.update(can_execute_exit=False, warning=warning, data_status="HELD",
               error_class=warning, exit_gate=warning, exit_gate_detail=str(detail)[:200])
    return out


def size_ok(q: Dict[str, Any], expected_quantity: float) -> Tuple[bool, str]:
    """Exact-size proof for a fresh quote: quantity echo and raw_amount at decimals."""
    try:
        from decimal import Decimal
        exp = float(expected_quantity)
        qq = q.get("requested_quantity", q.get("quantity"))
        if qq is None:
            return False, "quantity_unproven"
        if abs(float(qq) - exp) > max(1e-12, 1e-9 * abs(exp)):
            return False, "quantity=%s expected=%s" % (qq, exp)
        dec = q.get("decimals")
        if dec is None:
            return False, "decimals_unproven"
        want = int(Decimal(str(exp)) * (Decimal(10) ** int(dec)))
        raw = int(str(q.get("raw_amount") or "0"))
        if abs(raw - want) > 1:
            return False, "raw_amount=%s expected=%s" % (raw, want)
        return True, ""
    except Exception as exc:
        return False, "size_unreadable:%s" % type(exc).__name__


def gate(position_id: int, mint: str, q: Any, *, now: float, max_age: float,
         conn_factory, expected_quantity: Optional[float] = None) -> Any:
    """Return q unchanged (tagged exit_gate='PASS') or a HELD copy without exit authority.
    expected_quantity is given for fresh quotes (the cached reader proves size itself)."""
    if not isinstance(q, dict) or not q.get("can_execute_exit"):
        return q
    fam = family_of(q)
    if not fam:
        return _held(q, "EXEC_SOURCE_NOT_EXACT_ROUTE", q.get("source"))
    if expected_quantity is not None:
        ok_sz, why_sz = size_ok(q, expected_quantity)
        if not ok_sz:
            return _held(q, "EXEC_AMOUNT_MISMATCH", why_sz)
    age = q.get("age_sec")
    try:
        age_f = float(age)
    except (TypeError, ValueError):
        age_f = max(0.0, now - _f(q.get("response_ts"), 0.0)) if q.get("response_ts") else 1e9
    if not (0.0 <= age_f <= float(max_age)):
        out = _held(q, "EXEC_QUOTE_STALE", "age=%.2f" % age_f)
        out["is_stale"] = True
        return out
    ok, why = coverage_ok(q)
    if not ok:
        return _held(q, "EXEC_RESERVE_UNDERCOVERED", why)
    t = tick_id(q)
    try:
        conn = conn_factory()
        try:
            if t:
                hit = conn.execute(
                    "SELECT integrity_state, quarantine_reason FROM mark_tape WHERE position_id=? "
                    "AND upstream_tick_id=? AND integrity_state LIKE 'QUARANTINED%' "
                    "ORDER BY ts DESC LIMIT 1", (int(position_id), t)).fetchone()
                if hit:
                    return _held(q, "EXEC_QUOTE_QUARANTINED", "tape:%s %s" % (hit[0], hit[1]))
            v = verdict_for(conn, position_id, mint, price=_f(q.get("price")),
                            raw_source=provider_of(q), subtype="router_executable", tick=t)
        finally:
            conn.close()
    except Exception as exc:
        out = dict(q)
        out["exit_gate"] = "TAPE_UNAVAILABLE"
        out["exit_gate_detail"] = type(exc).__name__
        log.warning("[EXIT_GATE_TAPE_UNAVAILABLE] pos=%s %s - previous behaviour kept",
                    position_id, type(exc).__name__)
        return out
    if v.get("quarantined"):
        return _held(q, "EXEC_QUOTE_QUARANTINED", "own:%s" % v.get("quarantine_reason"))
    out = dict(q)
    out["exit_gate"] = "PASS"
    return out


# --------------------------------------------------------------- evidence ----
_EVIDENCE_DDL = """
CREATE TABLE IF NOT EXISTS exit_quote_evidence (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  evidence_id TEXT UNIQUE,
  position_id INTEGER, mint_address TEXT, kind TEXT,
  source TEXT, qualified_source TEXT, provider_identity TEXT,
  price REAL, age_sec REAL, request_ts REAL, response_ts REAL,
  context_slot INTEGER, raw_amount TEXT, quote_out_raw TEXT, min_out_raw TEXT,
  can_execute_exit INTEGER, warning TEXT, exit_gate TEXT,
  recorded_at REAL, payload_json TEXT);
CREATE INDEX IF NOT EXISTS idx_xqe_pos ON exit_quote_evidence(position_id, recorded_at);
CREATE TABLE IF NOT EXISTS exit_close_evidence (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  position_id INTEGER, closed_recorded_at REAL, exit_price REAL, exit_reason TEXT,
  evidence_id TEXT, quote_source TEXT, quote_age_sec REAL, closure_mode TEXT);
CREATE INDEX IF NOT EXISTS idx_xce_pos ON exit_close_evidence(position_id);
"""


def _jsonable(q):
    return {str(k): (v if isinstance(v, (str, int, float, bool)) or v is None else str(v))
            for k, v in q.items() if not str(k).startswith("_")}


# EVIDENCE_OUTBOX_R4_20261206: schema runs once per process per DB (startup or first use), never per write.
_EVIDENCE_MIGRATION = (
    ("exit_close_evidence", "outbox_key", "TEXT"),
)
_EVIDENCE_INDEXES = (
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_xce_outbox_key ON exit_close_evidence(outbox_key) WHERE outbox_key IS NOT NULL",
)
_SCHEMA_READY = set()
_SCHEMA_LOCK = threading.Lock()


def _db_key(c) -> str:
    try:
        return str(c.execute("PRAGMA database_list").fetchone()[2] or ":memory:")
    except Exception:
        return "?"


def _ensure_schema_on(c) -> None:
    key = _db_key(c)
    if key in _SCHEMA_READY:
        return
    with _SCHEMA_LOCK:
        if key in _SCHEMA_READY:
            return
        c.executescript(_EVIDENCE_DDL)
        for table, col, typ in _EVIDENCE_MIGRATION:
            have = {r[1] for r in c.execute("PRAGMA table_info(%s)" % table).fetchall()}
            if col not in have:
                c.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, col, typ))
        for ddl in _EVIDENCE_INDEXES:
            c.execute(ddl)
        c.commit()
        _SCHEMA_READY.add(key)


def ensure_evidence_schema(conn_factory) -> Any:
    """Startup hook. Returns True or the full error text. Never raises."""
    try:
        c = conn_factory()
        try:
            _ensure_schema_on(c)
        finally:
            c.close()
        return True
    except Exception as exc:
        return "%s: %s" % (type(exc).__name__, exc)


def _quote_row(position_id, mint, q, kind, eid, now):
    return {"evidence_id": eid, "position_id": int(position_id), "mint_address": str(mint or ""), "kind": kind,
            "source": str(q.get("source") or ""), "qualified_source": str(q.get("qualified_source") or ""),
            "provider_identity": str(q.get("provider_identity") or ""), "price": _f(q.get("price")),
            "age_sec": _f(q.get("age_sec"), -1.0), "request_ts": _f(q.get("request_ts")),
            "response_ts": _f(q.get("response_ts")), "context_slot": int(_f(q.get("context_slot"))),
            "raw_amount": str(q.get("raw_amount") or ""), "quote_out_raw": str(q.get("quote_out_raw") or ""),
            "min_out_raw": str(q.get("min_out_raw") or ""), "can_execute_exit": 1 if q.get("can_execute_exit") else 0,
            "warning": str(q.get("warning") or ""), "exit_gate": str(q.get("exit_gate") or ""), "recorded_at": now,
            "payload_json": json.dumps(_jsonable(q), sort_keys=True, default=str)[:20000]}


_QUOTE_COLS = ("evidence_id", "position_id", "mint_address", "kind", "source", "qualified_source", "provider_identity",
               "price", "age_sec", "request_ts", "response_ts", "context_slot", "raw_amount", "quote_out_raw",
               "min_out_raw", "can_execute_exit", "warning", "exit_gate", "recorded_at", "payload_json")


def write_quote_evidence_row(conn_factory, row: Dict[str, Any]) -> Tuple[bool, str]:
    """INSERT OR IGNORE on the unique evidence_id: safe to repeat. Returns (ok, full error text)."""
    try:
        c = conn_factory()
        try:
            _ensure_schema_on(c)
            c.execute("INSERT OR IGNORE INTO exit_quote_evidence(%s) VALUES(%s)"
                      % (", ".join(_QUOTE_COLS), ",".join("?" * len(_QUOTE_COLS))), tuple(row[k] for k in _QUOTE_COLS))
            c.commit()
        finally:
            c.close()
        return True, ""
    except Exception as exc:
        return False, ("%s: %s" % (type(exc).__name__, exc))[:500]


def persist_quote_evidence(conn_factory, position_id: int, mint: str, q: Any, kind: str) -> Any:
    """Persist a fallback/live liquidation payload with position linkage; return q
    copy carrying exit_evidence_id. Never raises; never changes authority.
    R4: on a failed write the row is spooled durably and replayed later under the same evidence_id."""
    if not isinstance(q, dict):
        return q
    out = dict(q)
    try:
        now = time.time()
        eid = "xq:%d:%s:%.6f" % (int(position_id), kind, now)
        row = _quote_row(position_id, mint, q, kind, eid, now)
    except Exception as exc:
        log.warning("[EXIT_EVIDENCE_PERSIST_FAILED] pos=%s kind=%s %s: %s (not spooled: unbuildable row)",
                    position_id, kind, type(exc).__name__, exc)
        return out
    ok, err = write_quote_evidence_row(conn_factory, row)
    if ok:
        out["exit_evidence_id"] = eid
        return out
    log.warning("[EXIT_EVIDENCE_PERSIST_FAILED] pos=%s kind=%s %s", position_id, kind, err)
    try:
        from services import evidence_outbox as _ob
        if _ob.spool_append({"kind": "quote", "evidence_id": eid, "row": row, "error": err}):
            out["exit_evidence_id"] = eid
            out["exit_evidence_status"] = "SPOOLED"
    except Exception as exc:
        log.error("[EXIT_EVIDENCE_SPOOL_FAILED] pos=%s kind=%s %s: %s", position_id, kind, type(exc).__name__, exc)
    return out


def record_close_evidence(conn_factory, position_id: int, *, exit_price: float, exit_reason: str,
                          evidence_id: str, quote_source: str, quote_age_sec, closure_mode: str,
                          outbox_key: Optional[str] = None, closed_recorded_at: Optional[float] = None,
                          return_error: bool = False):
    """One exit_close_evidence row. With outbox_key the insert is idempotent (unique key). Never raises.
    return_error=True -> (ok, full error text); otherwise None, as before."""
    ok, err = False, ""
    try:
        c = conn_factory()
        try:
            _ensure_schema_on(c)
            c.execute(
                "INSERT OR IGNORE INTO exit_close_evidence(position_id, closed_recorded_at, exit_price, exit_reason, "
                "evidence_id, quote_source, quote_age_sec, closure_mode, outbox_key) VALUES(?,?,?,?,?,?,?,?,?)",
                (int(position_id), float(closed_recorded_at) if closed_recorded_at else time.time(), _f(exit_price),
                 str(exit_reason)[:160], str(evidence_id or ""), str(quote_source or "")[:120],
                 (None if quote_age_sec is None else _f(quote_age_sec)), str(closure_mode or ""), outbox_key))
            c.commit()
        finally:
            c.close()
        ok = True
    except Exception as exc:
        err = ("%s: %s" % (type(exc).__name__, exc))[:500]
        log.warning("[EXIT_CLOSE_EVIDENCE_FAILED] pos=%s %s", position_id, err)
    return (ok, err) if return_error else None


def evidence_id_of(q: Any) -> str:
    if not isinstance(q, dict):
        return ""
    return str(q.get("exit_evidence_id") or "")


def probe_trigger_fields(pr: Any, position: Dict[str, Any]) -> Tuple[str, Optional[float]]:
    """Trigger source/age for the stop-realisability probe taken from the ACTING
    quote (D57S1 #6: the label came from the position's last stored mark)."""
    try:
        if isinstance(pr, dict) and _f(pr.get("price")) > 0:
            src = str(pr.get("qualified_source") or pr.get("source") or "router")
            eid = evidence_id_of(pr)
            label = ("%s#%s" % (src, eid)) if eid else src
            age = _f(pr.get("age_sec"), -1.0)
            if pr.get("_t_mono") is not None:
                age += max(0.0, time.monotonic() - _f(pr.get("_t_mono")))
            return label[:64], (age if age >= 0 else None)
    except Exception:
        pass
    src = str(position.get("mark_source") or position.get("price_source") or "")
    age = ((time.time() - float(position.get("last_marked_at")))
           if position.get("last_marked_at") else None)
    return src, age
