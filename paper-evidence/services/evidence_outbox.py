"""
evidence_outbox.py - EVIDENCE_OUTBOX_R4_20261206 (offline candidate; not deployed)

Durable, idempotent evidence persistence for exit evidence (R4-1).

Problem (D57S1A): the canonical close commits on the matrix DB, then its evidence row is written to the separate
price-truth DB on a new connection, after per-write DDL, with a 3.5 s busy wait. When another process holds the
price-truth write lock the evidence row is silently lost (10 closes, 146 quote-evidence rows; log text = class name).

Design:
  * Close evidence: an outbox row is written INSIDE the close's own BEGIN IMMEDIATE transaction on the matrix DB
    (`enqueue_close_in_txn`). It commits or rolls back with the close: no booked close without an evidence intent,
    no evidence intent without a booked close. One row per position (`outbox_key = close:<position_id>`).
  * Delivery copies the row to price-truth `exit_close_evidence` with INSERT OR IGNORE on the same key, then marks
    the outbox row DELIVERED. A crash between the two leaves it PENDING and the next delivery is a no-op insert plus
    the mark, so redelivery can never duplicate. Delivery claims a row with a short lease so concurrent deliverers
    (engine threads, a second process, the reconcile tool) do not work on the same row; the unique key makes even a
    double delivery harmless.
  * Quote evidence (persist_quote_evidence) is not part of a close transaction. When its write fails it is appended
    to a per-process durable spool file (fsync) and replayed later with INSERT OR IGNORE on its unique evidence_id.
  * Failures keep the full error text, are counted and stay visible (PENDING / spooled) until delivered.
  * Schema DDL runs once (startup, or first use in a process), never before every write.

Nothing here changes close accounting, the booked fill, the haircut, fees, or any quote/exit gate. Delivery is
record-only: it never blocks, retries or alters a close.
"""
from __future__ import annotations

import glob
import json
import logging
import os
import threading
import time
from typing import Any, Callable, Dict, Optional

log = logging.getLogger("EXEC_ENGINE")

VERSION = "EVIDENCE_OUTBOX_R4_20261206"
LEASE_SEC = 30.0
DRAIN_EVERY_SEC = 15.0
MAX_BACKOFF_SEC = 60.0
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPOOL_DIR = os.path.join(_ROOT, "runtime", "evidence_spool")

OUTBOX_DDL = """
CREATE TABLE IF NOT EXISTS exit_evidence_outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  outbox_key TEXT NOT NULL UNIQUE,
  kind TEXT NOT NULL,
  position_id INTEGER NOT NULL,
  payload_json TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'PENDING',
  attempts INTEGER NOT NULL DEFAULT 0,
  last_error TEXT,
  created_at REAL NOT NULL,
  last_attempt_at REAL,
  delivered_at REAL,
  claimed_by TEXT,
  claim_until REAL);
CREATE INDEX IF NOT EXISTS idx_eeo_status ON exit_evidence_outbox(status, id);
CREATE VIEW IF NOT EXISTS v_close_evidence_status AS
  SELECT p.id AS position_id, p.closed_at AS closed_at, p.exit_reason AS exit_reason,
         COALESCE(o.status, 'NO_OUTBOX') AS evidence_status, o.attempts AS attempts, o.last_error AS last_error
  FROM paper_positions p LEFT JOIN exit_evidence_outbox o ON o.outbox_key = 'close:' || p.id
  WHERE p.status = 'CLOSED';
"""

_LOCK = threading.Lock()          # serialises delivery and spool rotation inside one process
_SPOOL_LOCK = threading.Lock()
_STATE = {"last_drain": 0.0, "delivered": 0, "failed_attempts": 0, "spooled": 0, "replayed": 0}


def _err(exc: BaseException) -> str:
    return ("%s: %s" % (type(exc).__name__, exc))[:500]


def _owner() -> str:
    return "%s:%d:%d" % (os.uname().nodename if hasattr(os, "uname") else "host", os.getpid(), threading.get_ident())


# ----------------------------------------------------------------- schema ----
def ensure_outbox_schema(conn) -> None:
    """Matrix-DB side. Called once at executor startup (ensure_executor_schema)."""
    conn.executescript(OUTBOX_DDL)


def close_evidence_fields(position_id: int, exit_price: float, exit_reason: str, exit_quote_audit: Optional[dict],
                          closure_mode: str) -> Dict[str, Any]:
    """Exactly the fields the D57S1A post-commit writer recorded (same defaults)."""
    xa = exit_quote_audit if isinstance(exit_quote_audit, dict) else {}
    age = xa.get("age_sec")
    return {"position_id": int(position_id), "exit_price": float(exit_price), "exit_reason": str(exit_reason)[:160],
            "evidence_id": str(xa.get("evidence_id") or ""),
            "quote_source": str(xa.get("source") or ("observational" if not xa else ""))[:120],
            "quote_age_sec": (None if age is None else float(age)), "closure_mode": str(closure_mode or "")}


def enqueue_close_in_txn(conn, position_id: int, *, exit_price: float, exit_reason: str,
                         exit_quote_audit: Optional[dict], closure_mode: str, now: float) -> None:
    """Inside the caller's open transaction. No DDL, no commit. Raises sqlite3.OperationalError('no such table')
    when the outbox schema is absent; the caller tolerates exactly that and nothing else."""
    f = close_evidence_fields(position_id, exit_price, exit_reason, exit_quote_audit, closure_mode)
    f["closed_recorded_at"] = float(now)
    conn.execute("INSERT OR IGNORE INTO exit_evidence_outbox(outbox_key, kind, position_id, payload_json, status, created_at) "
                 "VALUES(?,?,?,?, 'PENDING', ?)",
                 ("close:%d" % int(position_id), "close", int(position_id), json.dumps(f, sort_keys=True), float(now)))


# --------------------------------------------------------------- delivery ----
def _backoff(attempts: int) -> float:
    return min(MAX_BACKOFF_SEC, 2.0 ** max(0, attempts - 1)) if attempts else 0.0


def deliver_pending(matrix_connect: Callable, truth_connect: Callable, *, key: Optional[str] = None,
                    limit: int = 50, ignore_backoff: bool = False) -> Dict[str, int]:
    """Deliver PENDING close evidence to price-truth. Never raises. Returns counts."""
    from services import exit_quote_gate as xqg
    res = {"delivered": 0, "failed": 0, "skipped_claimed": 0, "skipped_backoff": 0}
    with _LOCK:
        try:
            mc = matrix_connect()
        except Exception as exc:
            log.warning("[EVIDENCE_OUTBOX] matrix connect failed: %s", _err(exc))
            res["failed"] += 1
            return res
        try:
            q = "SELECT id, outbox_key, payload_json, attempts, last_attempt_at FROM exit_evidence_outbox WHERE status='PENDING'"
            rows = mc.execute(q + (" AND outbox_key=?" if key else "") + " ORDER BY id LIMIT ?",
                              ((key, int(limit)) if key else (int(limit),))).fetchall()
            for r in rows:
                rid, okey, payload, attempts, last_at = r[0], r[1], r[2], int(r[3] or 0), r[4]
                now = time.time()
                if not ignore_backoff and last_at and now - float(last_at) < _backoff(attempts):
                    res["skipped_backoff"] += 1
                    continue
                cur = mc.execute("UPDATE exit_evidence_outbox SET claimed_by=?, claim_until=? WHERE id=? AND status='PENDING' "
                                 "AND (claim_until IS NULL OR claim_until < ?)", (_owner(), now + LEASE_SEC, rid, now))
                _commit(mc)
                if getattr(cur, "rowcount", 0) != 1:
                    res["skipped_claimed"] += 1
                    continue
                f = json.loads(payload)
                ok, err = xqg.record_close_evidence(truth_connect, f["position_id"], exit_price=f["exit_price"],
                                                    exit_reason=f["exit_reason"], evidence_id=f["evidence_id"],
                                                    quote_source=f["quote_source"], quote_age_sec=f["quote_age_sec"],
                                                    closure_mode=f["closure_mode"], outbox_key=okey,
                                                    closed_recorded_at=f.get("closed_recorded_at"), return_error=True)
                if ok:
                    mc.execute("UPDATE exit_evidence_outbox SET status='DELIVERED', delivered_at=?, attempts=attempts+1, "
                               "last_attempt_at=?, claimed_by=NULL, claim_until=NULL WHERE id=?", (time.time(), time.time(), rid))
                    res["delivered"] += 1
                else:
                    mc.execute("UPDATE exit_evidence_outbox SET attempts=attempts+1, last_error=?, last_attempt_at=?, "
                               "claimed_by=NULL, claim_until=NULL WHERE id=?", (err, time.time(), rid))
                    res["failed"] += 1
                    log.warning("[EVIDENCE_PENDING] %s attempt=%d stays PENDING (recoverable): %s", okey, attempts + 1, err)
                _commit(mc)
        except Exception as exc:
            res["failed"] += 1
            log.warning("[EVIDENCE_OUTBOX] delivery pass failed: %s", _err(exc))
        finally:
            try:
                mc.close()
            except Exception:
                pass
    _STATE["delivered"] += res["delivered"]
    _STATE["failed_attempts"] += res["failed"]
    return res


def _commit(conn) -> None:
    if getattr(conn, "in_transaction", False):
        conn.commit()


def after_close_commit(matrix_connect: Callable, truth_connect: Callable, position_id: int, *, exit_price: float,
                       exit_reason: str, exit_quote_audit: Optional[dict], closure_mode: str) -> str:
    """Called once after a committed canonical close. Never raises. Returns the evidence state."""
    key = "close:%d" % int(position_id)
    try:
        mc = matrix_connect()
        try:
            has = mc.execute("SELECT status FROM exit_evidence_outbox WHERE outbox_key=?", (key,)).fetchone()
        finally:
            mc.close()
    except Exception as exc:
        has = None
        log.warning("[EVIDENCE_OUTBOX] outbox unavailable for %s (%s): legacy write with spool fallback", key, _err(exc))
    if has is not None:
        if has[0] == "DELIVERED":
            return "DELIVERED"
        r = deliver_pending(matrix_connect, truth_connect, key=key, ignore_backoff=True)
        return "DELIVERED" if r["delivered"] else "PENDING"
    # Legacy path (outbox schema absent): direct write, durable spool on failure.
    from services import exit_quote_gate as xqg
    f = close_evidence_fields(position_id, exit_price, exit_reason, exit_quote_audit, closure_mode)
    f["closed_recorded_at"] = time.time()
    ok, err = xqg.record_close_evidence(truth_connect, position_id, exit_price=f["exit_price"], exit_reason=f["exit_reason"],
                                        evidence_id=f["evidence_id"], quote_source=f["quote_source"],
                                        quote_age_sec=f["quote_age_sec"], closure_mode=f["closure_mode"], outbox_key=key,
                                        closed_recorded_at=f["closed_recorded_at"], return_error=True)
    if ok:
        return "DELIVERED"
    spool_append({"kind": "close", "outbox_key": key, "fields": f, "error": err})
    return "SPOOLED"


# ------------------------------------------------------------------ spool ----
def _spool_path(pid: Optional[int] = None) -> str:
    return os.path.join(SPOOL_DIR, "evidence.%d.jsonl" % (pid or os.getpid()))


def spool_append(record: Dict[str, Any]) -> bool:
    """Append one record durably (write + flush + fsync + close). Never raises."""
    rec = dict(record)
    rec.setdefault("spooled_at", time.time())
    rec["spool_version"] = VERSION
    line = json.dumps(rec, sort_keys=True, default=str) + "\n"
    with _SPOOL_LOCK:
        try:
            os.makedirs(SPOOL_DIR, exist_ok=True)
            with open(_spool_path(), "a", encoding="utf-8") as fh:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())
            _STATE["spooled"] += 1
            log.warning("[EVIDENCE_SPOOLED] kind=%s key=%s (recoverable; replay pending)", rec.get("kind"),
                        rec.get("outbox_key") or rec.get("evidence_id"))
            return True
        except Exception as exc:
            log.error("[EVIDENCE_SPOOL_FAILED] kind=%s: %s", rec.get("kind"), _err(exc))
            return False


def _pid_alive(pid: int) -> bool:
    if pid == os.getpid():
        return True
    if os.name == "nt":
        try:
            import ctypes
            h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return False
            code = ctypes.c_ulong()
            ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
            ctypes.windll.kernel32.CloseHandle(h)
            return code.value == 259  # STILL_ACTIVE
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except Exception:
        return True


def spool_files() -> list:
    return sorted(glob.glob(os.path.join(SPOOL_DIR, "evidence.*.jsonl")))


def replay_spool(truth_connect: Callable) -> Dict[str, int]:
    """Replay spool files owned by this process or by processes that are no longer running. A live process's
    spool is never touched by another process. Idempotent (INSERT OR IGNORE on unique keys). Never raises."""
    from services import exit_quote_gate as xqg
    res = {"files": 0, "replayed": 0, "failed": 0, "corrupt": 0, "skipped_live_owner": 0}
    for path in spool_files():
        name = os.path.basename(path)
        try:
            owner = int(name.split(".")[1])
        except (IndexError, ValueError):
            continue
        if owner != os.getpid() and _pid_alive(owner):
            res["skipped_live_owner"] += 1
            continue
        claimed = path + ".replaying.%d" % os.getpid()
        with _SPOOL_LOCK:   # own file: no append can interleave with the rename
            try:
                os.replace(path, claimed)
            except OSError:
                continue
        res["files"] += 1
        keep, bad = [], []
        for raw in open(claimed, encoding="utf-8").read().splitlines():
            if not raw.strip():
                continue
            try:
                rec = json.loads(raw)
            except ValueError:
                bad.append(raw)          # torn last line from an interrupted append: kept for inspection
                continue
            ok, err = _replay_one(xqg, truth_connect, rec)
            if ok:
                res["replayed"] += 1
            else:
                res["failed"] += 1
                rec["error"] = err
                keep.append(rec)
        for rec in keep:
            spool_append(rec)           # back into this process's spool, still visible and recoverable
        if bad:
            res["corrupt"] += len(bad)
            with open(claimed + ".corrupt", "a", encoding="utf-8") as fh:
                fh.write("\n".join(bad) + "\n")
        os.remove(claimed)
    # Leftover claimed files from a replayer that died mid-replay
    for claimed in glob.glob(os.path.join(SPOOL_DIR, "evidence.*.jsonl.replaying.*")):
        if claimed.endswith(".corrupt"):
            continue
        try:
            claimer = int(claimed.rsplit(".", 1)[1])
        except ValueError:
            continue
        if claimer != os.getpid() and not _pid_alive(claimer):
            try:
                os.replace(claimed, os.path.join(SPOOL_DIR, "evidence.%d.jsonl" % claimer))
            except OSError:
                pass
    _STATE["replayed"] += res["replayed"]
    return res


def _replay_one(xqg, truth_connect, rec):
    if rec.get("kind") == "close":
        f = rec["fields"]
        return xqg.record_close_evidence(truth_connect, f["position_id"], exit_price=f["exit_price"],
                                         exit_reason=f["exit_reason"], evidence_id=f["evidence_id"],
                                         quote_source=f["quote_source"], quote_age_sec=f["quote_age_sec"],
                                         closure_mode=f["closure_mode"], outbox_key=rec["outbox_key"],
                                         closed_recorded_at=f.get("closed_recorded_at"), return_error=True)
    if rec.get("kind") == "quote":
        return xqg.write_quote_evidence_row(truth_connect, rec["row"])
    return False, "unknown spool kind %r" % rec.get("kind")


# --------------------------------------------------------- startup / loop ----
def startup(matrix_connect: Callable, truth_connect: Callable) -> Dict[str, Any]:
    """Once per engine start: schema, spool replay, outbox drain. Never raises."""
    from services import exit_quote_gate as xqg
    out: Dict[str, Any] = {"version": VERSION}
    out["truth_schema"] = xqg.ensure_evidence_schema(truth_connect)
    out["spool"] = replay_spool(truth_connect)
    out["outbox"] = deliver_pending(matrix_connect, truth_connect, limit=10000, ignore_backoff=True)
    out["pending_after"] = pending_count(matrix_connect)
    log.info("[EVIDENCE_RECOVERY_STARTUP] %s", json.dumps(out, sort_keys=True, default=str))
    _STATE["last_drain"] = time.time()
    return out


def maybe_drain(matrix_connect: Callable, truth_connect: Callable) -> Optional[Dict[str, int]]:
    """Called from the engine loop. Time-gated; a no-op SELECT when nothing is pending. Never raises."""
    if time.time() - _STATE["last_drain"] < DRAIN_EVERY_SEC:
        return None
    _STATE["last_drain"] = time.time()
    try:
        r = deliver_pending(matrix_connect, truth_connect)
        if spool_files():
            r = dict(r, **{"spool_" + k: v for k, v in replay_spool(truth_connect).items()})
        return r
    except Exception as exc:
        log.warning("[EVIDENCE_OUTBOX] drain failed: %s", _err(exc))
        return None


def pending_count(matrix_connect: Callable) -> Optional[int]:
    try:
        c = matrix_connect()
        try:
            return int(c.execute("SELECT count(*) FROM exit_evidence_outbox WHERE status='PENDING'").fetchone()[0])
        finally:
            c.close()
    except Exception:
        return None


def stats() -> Dict[str, Any]:
    return dict(_STATE, spool_files=len(spool_files()))
