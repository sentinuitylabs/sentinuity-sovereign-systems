"""Dataset Gatekeeper: explicit, fail-closed permissions for every dataset and workflow.

decide(dataset_id, workflow) answers allowed / denied with reasons and obligations (attribution, non-publication).
Unknown datasets, unknown workflows, unknown/hold/denied permissions and missing source verification all DENY.

Source verification (required before anything beyond metadata discovery):
  a record in <state>/verifications/<DS>.json written by `foundry verify-source`, containing the pinned revision,
  the publisher (repo owner) as observed, the licence string observed on the card, the licence text hash and the
  per-file SHA-256 manifest. The licence observed must equal the register's SPDX id, and the repo must be the
  register's original (never a mirror). Ingestion additionally requires every file hash to match the manifest.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "registry" / "datasets.json"
STATE = Path(os.environ.get("SENTINUITY_FOUNDRY_STATE", Path.home() / ".local" / "state" / "sentinuity-foundry"))
DATA_ROOT = Path(os.environ.get("SENTINUITY_FOUNDRY_DATA", Path.home() / ".local" / "share" / "sentinuity-foundry" / "data"))
ALLOW = {"allowed", "allowed_with_attribution"}
NEEDS_VERIFICATION = {"internal_research", "experiment_campaign", "business_use", "derived_private", "publish_aggregates", "redistribute_raw"}
NEEDS_PIN = {"download"}


class GateDenied(PermissionError):
    pass


@dataclass(frozen=True)
class Decision:
    dataset_id: str
    workflow: str
    allowed: bool
    reasons: tuple
    obligations: tuple = ()
    verification_sha256: str | None = None

    def require(self) -> "Decision":
        if not self.allowed:
            raise GateDenied(f"{self.dataset_id}/{self.workflow} denied: " + "; ".join(self.reasons))
        return self


def _load(path=REGISTER):
    reg = json.loads(Path(path).read_text())
    return reg, {d["id"]: d for d in reg["datasets"]}


def verification_path(ds_id: str, state=None) -> Path:
    return Path(state or STATE) / "verifications" / f"{ds_id}.json"


def load_verification(ds_id: str, state=None):
    p = verification_path(ds_id, state)
    if not p.is_file():
        return None, None
    raw = p.read_bytes()
    try:
        return json.loads(raw), hashlib.sha256(raw).hexdigest()
    except ValueError:
        return None, None


def _check_verification(ds: dict, v: dict) -> list[str]:
    problems = []
    if not v:
        return ["no source verification record (run `foundry verify-source` after inspecting metadata)"]
    if v.get("dataset_id") != ds["id"]: problems.append("verification record is for a different dataset")
    if ds.get("repo_id") and v.get("repo_id") != ds["repo_id"]: problems.append(f"verified repo {v.get('repo_id')!r} is not the register original {ds['repo_id']!r}")
    if v.get("repo_id") in (ds.get("mirrors_rejected") or []): problems.append("verified repo is a rejected mirror")
    rev = str(v.get("revision") or "")
    if len(rev) != 40 or any(c not in "0123456789abcdef" for c in rev): problems.append("revision must be a pinned 40-hex commit")
    spdx = (ds.get("licence") or {}).get("spdx")
    if not spdx or str(v.get("licence_observed", "")).lower() != spdx.lower(): problems.append(f"observed licence {v.get('licence_observed')!r} does not match register {spdx!r}")
    if not v.get("licence_text_sha256"): problems.append("licence text not captured")
    if (ds.get("licence") or {}).get("conflict"): problems.append("register records a licence conflict")
    owner = (ds.get("repo_id") or "/").split("/")[0]
    if owner and v.get("publisher_observed") != owner: problems.append("publisher observed does not match repo owner")
    if not v.get("files") or not all(len(str(f.get("sha256", ""))) == 64 for f in v["files"]): problems.append("file SHA-256 manifest missing or incomplete")
    if v.get("approved_by") != "owner": problems.append("verification not approved by the owner")
    return problems


def decide(ds_id: str, workflow: str, *, register=REGISTER, state=None) -> Decision:
    reg, by_id = _load(register)
    if workflow not in reg["workflows"]:
        return Decision(ds_id, workflow, False, (f"unknown workflow {workflow!r}",))
    ds = by_id.get(ds_id)
    if ds is None:
        return Decision(ds_id, workflow, False, ("dataset not in register",))
    p = ds["permissions"].get(workflow, "unknown")
    reasons, obligations = [], []
    if p not in ALLOW:
        why = {"hold": ds.get("hold_reason", "held by project decision"), "denied": ds.get("use_restriction", "denied by terms or project decision"),
               "unknown": "permission unknown (unverified terms) -> denied"}.get(p, f"unrecognised permission value {p!r}")
        return Decision(ds_id, workflow, False, (f"permission={p}: {why}",))
    if ds.get("data_class") in (None, "UNVERIFIED") and workflow != "discovery":
        return Decision(ds_id, workflow, False, ("data class unverified",))
    vrec, vsha = load_verification(ds_id, state)
    if workflow in NEEDS_PIN and workflow != "discovery":
        if not vrec or len(str(vrec.get("revision") or "")) != 40:
            return Decision(ds_id, workflow, False, ("download requires a pinned revision recorded by verify-source (metadata step)",))
        if vrec.get("repo_id") != ds.get("repo_id"):
            return Decision(ds_id, workflow, False, ("download target is not the register original",))
    if workflow in NEEDS_VERIFICATION:
        probs = _check_verification(ds, vrec)
        if probs:
            return Decision(ds_id, workflow, False, tuple(probs))
    if p == "allowed_with_attribution":
        obligations.append("attribution: " + ds.get("attribution", ds.get("publisher", ds_id)))
    if workflow == "publish_aggregates":
        obligations.append("aggregates only: no rows, no per-wallet or per-trade records, no raw provider payloads")
    if ds["permissions"].get("redistribute_raw") != "allowed":
        obligations.append("raw rows must stay in the private data store")
    reasons.append(f"permission={p}")
    return Decision(ds_id, workflow, True, tuple(reasons), tuple(obligations), vsha)


def assert_private_store(path: Path) -> Path:
    """Private data must never live inside a git work tree (so it cannot be committed or published by accident)."""
    p = Path(path).resolve()
    for parent in [p, *p.parents]:
        if (parent / ".git").exists():
            raise GateDenied(f"private data path {p} is inside a git work tree ({parent}); refusing")
    return p
