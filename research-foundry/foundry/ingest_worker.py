"""Sandboxed ingestion worker. Run only via foundry.ingest.ingest_file(); never imports dataset code.

argv: <job.json>. Reads one approved file (Parquet / CSV / JSONL, optionally .gz), maps columns through a reviewed
profile, writes normalised Parquet partitions to the private store, prints a JSON result line.
"""
import gzip, io, json, os, resource, socket, sys, time


def _no_network():
    def blocked(*a, **k): raise OSError("network disabled in ingestion worker")
    socket.socket.connect = blocked; socket.create_connection = blocked; socket.getaddrinfo = blocked


def _limits(job):
    resource.setrlimit(resource.RLIMIT_AS, (job["max_address_space_bytes"],) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (job["max_cpu_s"],) * 2)
    resource.setrlimit(resource.RLIMIT_FSIZE, (job["max_output_file_bytes"],) * 2)
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    try: os.nice(10)
    except OSError: pass


def _pick(cols, candidates):
    for c in candidates:
        if c in cols: return c
    return None


def _seccomp():
    import importlib.util
    spec = importlib.util.spec_from_file_location("foundry_sandbox", os.path.join(os.path.dirname(os.path.abspath(__file__)), "sandbox.py"))
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod.deny_network()


def main():
    try:
        isolation = _seccomp()                              # kernel filter first, before any parser code is imported
    except Exception as e:                                  # noqa: BLE001
        print(json.dumps({"ok": False, "error": f"network sandbox unavailable: {e}"})); return
    with open(sys.argv[1]) as _f: job = json.load(_f)
    for extra in job.get("sys_path_extra", []):          # the vetted pyarrow install only (passed by the parent)
        if extra not in sys.path: sys.path.append(extra)
    _no_network(); _limits(job)
    import pyarrow as pa, pyarrow.parquet as pq, pyarrow.csv as pacsv, pyarrow.compute as pc, pyarrow.json as pajson
    prof = job["profile"]; path = job["path"]; fmt = job["format"]
    t0 = time.time()
    if fmt == "parquet":
        src = pq.ParquetFile(path, memory_map=False)
        cols = set(src.schema_arrow.names)
    else:
        raw = open(path, "rb")
        stream = gzip.GzipFile(fileobj=raw) if path.endswith(".gz") else raw
        cap = job["max_decompressed_bytes"]; data = stream.read(cap + 1)
        if len(data) > cap: raise SystemExit(json.dumps({"ok": False, "error": "decompressed size exceeds cap"}))
        if path.endswith(".gz") and len(data) > job["max_decompression_ratio"] * os.path.getsize(path):
            raise SystemExit(json.dumps({"ok": False, "error": "decompression ratio exceeds cap"}))
        table = pacsv.read_csv(io.BytesIO(data)) if fmt == "csv" else pajson.read_json(io.BytesIO(data))
        cols = set(table.column_names)
    mapping, missing = {}, []
    for canon, spec in prof["fields"].items():
        got = _pick(cols, spec["candidates"])
        if got is None and spec.get("required"): missing.append(canon)
        mapping[canon] = got
    if missing:
        print(json.dumps({"ok": False, "error": "required columns missing", "missing": missing, "columns_seen": sorted(cols)[:200]})); return
    use = [c for c in mapping.values() if c]
    out_dir = job["out_dir"]; os.makedirs(out_dir, exist_ok=True)
    rows = 0; parts = 0; flags_count = {}

    def norm(batch):
        nonlocal flags_count
        t = pa.table({k: batch.column(v) for k, v in mapping.items() if v})
        if "event_time" in t.column_names and pa.types.is_timestamp(t.schema.field("event_time").type):
            t = t.set_column(t.column_names.index("event_time"), "event_time", pc.divide(pc.cast(pc.cast(t["event_time"], pa.timestamp("us", "UTC")), pa.int64()), 1e6))
        for k, v in prof.get("constants", {}).items():
            t = t.append_column(k, pa.array([v] * t.num_rows))
        for canon in mapping:
            if mapping[canon] is None:
                flags_count[f"MISSING_{canon.upper()}"] = flags_count.get(f"MISSING_{canon.upper()}", 0) + t.num_rows
        return t

    batches = src.iter_batches(batch_size=job["batch_rows"], columns=use) if fmt == "parquet" else table.select(use).to_batches(job["batch_rows"])
    for b in batches:
        rows += b.num_rows
        if rows > job["max_rows"]:
            print(json.dumps({"ok": False, "error": f"row cap {job['max_rows']} exceeded", "rows_read": rows})); return
        t = norm(b)
        pq.write_table(t, os.path.join(out_dir, f"part-{parts:05d}.parquet"), compression="zstd")
        parts += 1
    print(json.dumps({"ok": True, "isolation": isolation, "rows": rows, "parts": parts, "mapping": mapping, "missing_optional": flags_count,
                      "seconds": round(time.time() - t0, 2),
                      "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)}))


if __name__ == "__main__":
    main()
