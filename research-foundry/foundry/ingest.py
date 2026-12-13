"""Safe, bounded ingestion of approved dataset files (Parquet, CSV, JSONL; optional gzip). Never executes dataset code.

Checks before the worker starts: gate permission (internal_research), private-store location, file is a regular
file inside the private store (no symlinks), file size cap, SHA-256 equals the verified manifest, magic bytes match
the declared format and are not a forbidden container (HDF5, pickle, zip, ELF, script shebang).
The worker runs in a separate interpreter (`python3 -I`), with a scrubbed environment and a mandatory kernel
seccomp filter that denies every non-AF_UNIX socket and io_uring before any parser code loads (works without user
namespaces, e.g. with apparmor_restrict_unprivileged_userns=1). Where the kernel also allows unprivileged network
namespaces, the worker additionally runs inside one. rlimits cap address space, CPU, output file size and open files.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import events, gate

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ROOT / "registry" / "profiles"
FORBIDDEN_MAGIC = {b"\x89HDF": "HDF5", b"\x80\x04": "pickle", b"\x80\x05": "pickle", b"PK\x03\x04": "zip", b"\x7fELF": "ELF binary", b"#!": "script"}
LIMITS = {"max_file_bytes": 2 * 1024**3, "max_rows": 60_000_000, "max_address_space_bytes": 3 * 1024**3, "max_cpu_s": 3600,
          "max_output_file_bytes": 1024**3, "max_decompressed_bytes": 2 * 1024**3, "max_decompression_ratio": 40, "batch_rows": 250_000}


class IngestError(RuntimeError):
    pass


def sha256(path, bufsize=1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(bufsize), b""): h.update(chunk)
    return h.hexdigest()


def sniff(path: Path, fmt: str) -> None:
    with open(path, "rb") as f:
        head = f.read(8); f.seek(-4, 2) if path.stat().st_size >= 8 else None; tail = f.read(4)
    for m, name in FORBIDDEN_MAGIC.items():
        if head.startswith(m): raise IngestError(f"forbidden container: {name}")
    if fmt == "parquet":
        if not (head.startswith(b"PAR1") and tail == b"PAR1"): raise IngestError("not a Parquet file (magic bytes)")
    elif path.suffix == ".gz":
        if not head.startswith(b"\x1f\x8b"): raise IngestError("declared .gz but not gzip")
    else:
        try: head.decode("utf-8")
        except UnicodeDecodeError: raise IngestError("text format expected (UTF-8)") from None


def _netns_available() -> bool:
    if not shutil.which("unshare"): return False
    try: return subprocess.run(["unshare", "-rn", "true"], capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.TimeoutExpired): return False


def ingest_file(ds_id: str, path, fmt: str, profile: str, out_dir, *, register=gate.REGISTER, state=None, data_root=None,
                limits=None, require_netns=False) -> dict:
    dec = gate.decide(ds_id, "internal_research", register=register, state=state).require()
    root = gate.assert_private_store(Path(data_root or gate.DATA_ROOT))
    p = Path(path)
    if p.is_symlink() or not p.is_file(): raise IngestError("input must be a regular file (no symlinks)")
    rp = p.resolve()
    if root not in rp.parents: raise IngestError("input file is outside the private data store")
    out = gate.assert_private_store(Path(out_dir))
    if root not in out.resolve().parents: raise IngestError("output is outside the private data store")
    lim = dict(LIMITS, **(limits or {}))
    if rp.stat().st_size > lim["max_file_bytes"]: raise IngestError("file exceeds size cap")
    if fmt not in ("parquet", "csv", "jsonl"): raise IngestError(f"format {fmt!r} not allowed")
    vrec, _ = gate.load_verification(ds_id, state)
    want = {f["path"]: f["sha256"] for f in vrec["files"]}
    rel = rp.relative_to(root).as_posix()
    got = sha256(rp)
    keys = [k for k in want if rel == k or rel.endswith("/" + k)]
    if not keys or all(want[k] != got for k in keys): raise IngestError(f"file hash {got[:12]}… for {rel} not in the verified manifest")
    sniff(rp, fmt)
    prof = json.loads((PROFILES / f"{profile}.json").read_text())
    if prof.get("dataset_id") not in (ds_id, "*"): raise IngestError("profile is for a different dataset")
    prof.setdefault("constants", {}).update({"dataset_id": ds_id, "revision": vrec["revision"], "licence_id": prof.get("licence_id", "UNVERIFIED"),
                                             "src_file": rel, "src_sha256": got})
    import importlib.util
    spec = importlib.util.find_spec("pyarrow")
    if spec is None or not spec.origin: raise IngestError("reviewed parser dependency pyarrow is not installed")
    job = dict(lim, path=str(rp), format=fmt, profile=prof, out_dir=str(out),
               sys_path_extra=[str(Path(spec.origin).resolve().parents[1])])
    with tempfile.TemporaryDirectory() as td:
        jp = Path(td) / "job.json"; jp.write_text(json.dumps(job))
        cmd = [sys.executable, "-I", str(ROOT / "foundry" / "ingest_worker.py"), str(jp)]
        netns = _netns_available()
        if require_netns and not netns: raise IngestError("network namespace unavailable and required")
        if netns: cmd = ["unshare", "-rn"] + cmd
        env = {"PATH": "/usr/bin:/bin", "HOME": td, "LANG": "C.UTF-8"}
        for k in ("PYTHONPATH",):
            if k in os.environ and "site-packages" in os.environ[k]: env[k] = os.environ[k]
        r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=lim["max_cpu_s"] + 60)
    line = (r.stdout.strip().splitlines() or [""])[-1]
    try: res = json.loads(line)
    except ValueError: res = {"ok": False, "error": "worker failed", "stderr": r.stderr[-800:]}
    res.update({"dataset_id": ds_id, "file": rel, "sha256": got, "gate": list(dec.reasons), "obligations": list(dec.obligations),
                "network_namespace": netns, "network_isolation": ("seccomp+netns" if netns else "seccomp") if res.get("isolation") else "none", "returncode": r.returncode})
    if res.get("ok"):
        (out / "INGEST_MANIFEST.json").write_text(json.dumps(res, indent=1))
    events.emit("gate>evidence", "ingest", f"{ds_id} {rel} ok={res.get('ok')} rows={res.get('rows')}", state=state)
    return res
