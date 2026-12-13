"""Metadata discovery, owner source verification and pinned, hash-checked download (Hugging Face datasets only).

Endpoint allowlist: https://huggingface.co/ (API, tree, resolve). No `datasets` library, no loading scripts,
no trust_remote_code. Downloads are refused unless the gate allows `download` for the pinned revision, the disk
budget leaves headroom, and each file's SHA-256 equals the LFS oid recorded at discovery.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import gate

ALLOWED_PREFIX = "https://huggingface.co/"
UA = "SentinuityFoundry/0.1 (paper-only research; dataset gate)"
DATA_EXT = (".parquet", ".csv", ".jsonl", ".json", ".jsonl.gz", ".csv.gz")


class FetchError(RuntimeError):
    pass


def _get(url, timeout=30, max_bytes=20_000_000):
    if not url.startswith(ALLOWED_PREFIX): raise FetchError(f"endpoint not on allowlist: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(max_bytes + 1)
    if len(data) > max_bytes: raise FetchError("metadata response too large")
    return data


def discover(ds_id: str, *, state=None) -> dict:
    """Metadata only: card, licence, publisher, pinned revision, file list with sizes and LFS SHA-256. No data files."""
    gate.decide(ds_id, "discovery", state=state).require()
    _, by_id = gate._load()
    repo = by_id[ds_id]["repo_id"]
    meta = json.loads(_get(f"{ALLOWED_PREFIX}api/datasets/{repo}"))
    rev = meta.get("sha")
    card = (meta.get("cardData") or {})
    tree = json.loads(_get(f"{ALLOWED_PREFIX}api/datasets/{repo}/tree/{rev}?recursive=true"))
    files = [{"path": f["path"], "size": f.get("size"), "sha256": (f.get("lfs") or {}).get("oid")}
             for f in tree if f.get("type") == "file"]
    readme = _get(f"{ALLOWED_PREFIX}datasets/{repo}/resolve/{rev}/README.md", max_bytes=2_000_000)
    lic_files = [f["path"] for f in files if f["path"].upper().startswith(("LICENSE", "LICENCE"))]
    lic_text = _get(f"{ALLOWED_PREFIX}datasets/{repo}/resolve/{rev}/{urllib.parse.quote(lic_files[0])}", max_bytes=500_000) if lic_files else b""
    snap = {"dataset_id": ds_id, "repo_id": meta.get("id"), "revision": rev, "publisher_observed": (meta.get("author") or repo.split("/")[0]),
            "licence_observed": card.get("license") if isinstance(card.get("license"), str) else json.dumps(card.get("license")),
            "gated": meta.get("gated"), "private": meta.get("private"), "last_modified": meta.get("lastModified"),
            "card_sha256": hashlib.sha256(readme).hexdigest(), "licence_file": lic_files[0] if lic_files else None,
            "licence_text_sha256": hashlib.sha256(lic_text or readme).hexdigest(),
            "licence_text_source": "LICENSE file" if lic_files else "dataset card (no separate licence file)",
            "files": files, "data_bytes": sum(int(f["size"] or 0) for f in files if f["path"].endswith(DATA_EXT)),
            "discovered_at": time.time(),
            "untrusted_content_note": "card text stored as data; never executed or followed as instructions"}
    d = Path(state or gate.STATE) / "discovery" / ds_id / str(rev); d.mkdir(parents=True, exist_ok=True)
    (d / "metadata.json").write_text(json.dumps(snap, indent=1)); (d / "README.md").write_bytes(readme)
    if lic_text: (d / "LICENSE.txt").write_bytes(lic_text)
    return snap


def verify_source(ds_id: str, revision: str, *, approved_by: str, state=None) -> dict:
    """Owner step. Turns a discovery snapshot into a verification record if, and only if, it matches the register."""
    if approved_by != "owner": raise FetchError("only the owner may approve a source verification")
    snap_p = Path(state or gate.STATE) / "discovery" / ds_id / revision / "metadata.json"
    if not snap_p.is_file(): raise FetchError("no discovery snapshot for that revision; run discover first")
    snap = json.loads(snap_p.read_text())
    files = [f for f in snap["files"] if f["path"].endswith(DATA_EXT) and f.get("sha256")]
    rec = {k: snap[k] for k in ("dataset_id", "repo_id", "revision", "publisher_observed", "licence_observed", "licence_text_sha256", "card_sha256")}
    rec.update({"files": files, "approved_by": approved_by, "approved_at": time.time()})
    _, by_id = gate._load()
    probs = gate._check_verification(by_id[ds_id], rec)
    if probs: raise FetchError("verification refused: " + "; ".join(probs))
    vp = gate.verification_path(ds_id, state); vp.parent.mkdir(parents=True, exist_ok=True)
    vp.write_text(json.dumps(rec, indent=1))
    return rec


def fetch(ds_id: str, *, files=None, budget_bytes=4 * 1024**3, min_free_bytes=20 * 1024**3, data_root=None, state=None) -> list:
    dec = gate.decide(ds_id, "download", state=state).require()
    vrec, _ = gate.load_verification(ds_id, state)
    root = gate.assert_private_store(Path(data_root or gate.DATA_ROOT)) / ds_id / vrec["revision"]
    want = [f for f in vrec["files"] if not files or f["path"] in files]
    total = sum(int(f["size"] or 0) for f in want)
    if total > budget_bytes: raise FetchError(f"selection is {total/1e9:.2f} GB, over the {budget_bytes/1e9:.2f} GB budget")
    root.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(root).free
    if free - total < min_free_bytes: raise FetchError(f"disk headroom too low ({free/1e9:.1f} GB free, need {min_free_bytes/1e9:.0f} GB after download)")
    done = []
    for f in want:
        dest = root / f["path"]; dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_file() and _sha(dest) == f["sha256"]: done.append(str(dest)); continue
        url = f"{ALLOWED_PREFIX}datasets/{vrec['repo_id']}/resolve/{vrec['revision']}/{urllib.parse.quote(f['path'])}"
        part = dest.with_suffix(dest.suffix + ".part"); h = hashlib.sha256(); n = 0
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as out:
            for chunk in iter(lambda: r.read(1 << 20), b""):
                n += len(chunk)
                if n > int(f["size"] or 0) * 1.01 + 1024: raise FetchError("download larger than declared size")
                h.update(chunk); out.write(chunk)
        if h.hexdigest() != f["sha256"]:
            part.unlink(missing_ok=True); raise FetchError(f"SHA-256 mismatch for {f['path']}")
        part.rename(dest); done.append(str(dest))
    return done


def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for c in iter(lambda: fh.read(1 << 20), b""): h.update(c)
    return h.hexdigest()
