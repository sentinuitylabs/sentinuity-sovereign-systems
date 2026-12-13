"""Canonical market evidence schema (Solana, Substrate, equities).

Four clocks are kept apart, because a historical event timestamp alone does not prove the information was
available at a simulated decision time:
  event_time        when it happened on the chain / exchange (block time, exchange timestamp)
  observation_time  when a collector (ours or the dataset's) actually observed it; None if unknown
  derivable_time    the earliest time a decision could have used it under declared latency assumptions
  ingestion_time    when Sentinuity ingested the file
pit_class:
  OBSERVED_PIT               observation_time recorded at capture (e.g. a forward capture with derivability stamps)
  DERIVED_FROM_EVENT_TIME    no observation clock; derivable_time = event_time + declared propagation latency
  RECONSTRUCTED_EX_POST      built after the fact (labels, backfills, graduation tables): never usable as a feature
"""
from __future__ import annotations

import hashlib
import json

SCHEMA = "sentinuity.evidence/1"
CHAINS = {"solana", "substrate", "equities"}
PIT = {"OBSERVED_PIT", "DERIVED_FROM_EVENT_TIME", "RECONSTRUCTED_EX_POST"}
EVENT_TYPES = {"trade", "failed_trade", "launch", "curve_snapshot", "graduation", "transfer", "extrinsic", "bar", "quote", "label"}
QUALITY = {"MISSING_RESERVES", "MISSING_PRICE", "FAILED_TX", "LEFT_CENSORED", "TIMEZONE_NORMALISED", "CAPTURE_GAP",
           "SYNTHETIC_ROW", "BACKFILLED", "VENDOR_FIELD", "DUPLICATE_DROPPED", "OUT_OF_ORDER"}
REQUIRED = ("schema", "record_id", "chain", "asset_id", "event_type", "event_time", "observation_time", "derivable_time",
            "ingestion_time", "source", "licence_id", "pit_class", "quality_flags", "payload", "row_hash")


class EvidenceError(ValueError):
    pass


def row_hash(payload: dict, source: dict) -> str:
    return hashlib.sha256(json.dumps({"p": payload, "s": source}, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def make(chain, asset_id, event_type, event_time, *, source, licence_id, payload, pit_class, ingestion_time,
         observation_time=None, latency_s=0.0, quality_flags=()):
    if pit_class == "OBSERVED_PIT":
        if observation_time is None:
            raise EvidenceError("OBSERVED_PIT requires observation_time")
        derivable = max(float(observation_time), float(event_time))
    elif pit_class == "DERIVED_FROM_EVENT_TIME":
        derivable = float(event_time) + float(latency_s)
    elif pit_class == "RECONSTRUCTED_EX_POST":
        derivable = None
    else:
        raise EvidenceError(f"unknown pit_class {pit_class!r}")
    rec = {"schema": SCHEMA, "chain": chain, "asset_id": str(asset_id), "event_type": event_type, "event_time": float(event_time),
           "observation_time": None if observation_time is None else float(observation_time), "derivable_time": derivable,
           "ingestion_time": float(ingestion_time), "source": source, "licence_id": licence_id, "pit_class": pit_class,
           "quality_flags": sorted(set(quality_flags)), "payload": payload}
    rec["row_hash"] = row_hash(payload, source)
    rec["record_id"] = rec["row_hash"][:24]
    return validate(rec)


def validate(rec: dict) -> dict:
    missing = [k for k in REQUIRED if k not in rec]
    if missing: raise EvidenceError(f"missing fields {missing}")
    if rec["schema"] != SCHEMA: raise EvidenceError("wrong schema")
    if rec["chain"] not in CHAINS: raise EvidenceError(f"unknown chain {rec['chain']!r}")
    if rec["event_type"] not in EVENT_TYPES: raise EvidenceError(f"unknown event_type {rec['event_type']!r}")
    if rec["pit_class"] not in PIT: raise EvidenceError("unknown pit_class")
    bad = set(rec["quality_flags"]) - QUALITY
    if bad: raise EvidenceError(f"unknown quality flags {sorted(bad)}")
    if rec["pit_class"] == "RECONSTRUCTED_EX_POST" and rec["derivable_time"] is not None:
        raise EvidenceError("reconstructed records have no derivable_time")
    if rec["pit_class"] != "RECONSTRUCTED_EX_POST" and (rec["derivable_time"] is None or rec["derivable_time"] < rec["event_time"]):
        raise EvidenceError("derivable_time must be >= event_time")
    for k in ("dataset_id", "revision", "file"):
        if k not in rec["source"]: raise EvidenceError(f"source.{k} missing")
    if row_hash(rec["payload"], rec["source"]) != rec["row_hash"]: raise EvidenceError("row_hash mismatch")
    return rec


def usable_as_feature(rec: dict, decision_time: float) -> bool:
    """The single rule every feature builder must apply: known by decision time, and not reconstructed after the fact."""
    return rec["pit_class"] != "RECONSTRUCTED_EX_POST" and rec["derivable_time"] is not None and rec["derivable_time"] <= decision_time
