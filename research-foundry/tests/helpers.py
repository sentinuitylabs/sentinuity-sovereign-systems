"""Test helpers: temporary registers, verification records and a SYNTHETIC_TEST_FIXTURE trades file.
The fixture exercises the pipeline only; campaigns run on it are labelled synthetic and are never evidence."""
import copy, hashlib, json, math, random, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REG = json.loads((ROOT / "registry" / "datasets.json").read_text())


def temp_env():
    td = Path(tempfile.mkdtemp(prefix="foundry_test_"))
    (td / "state").mkdir(); (td / "data").mkdir()
    return td


def register_with_fixture(td: Path, licence="CC-BY-4.0", perms_override=None):
    reg = copy.deepcopy(REG)
    perm = {w: "allowed_with_attribution" for w in reg["workflows"]}; perm["redistribute_raw"] = "denied"
    perm.update(perms_override or {})
    reg["datasets"].append({"id": "DS-T01", "name": "SYNTHETIC_TEST_FIXTURE trades", "source": "huggingface", "repo_id": "fixture-owner/fixture",
                            "publisher": "fixture-owner", "licence": {"spdx": licence, "conflict": None}, "permissions": perm,
                            "data_class": "synthetic_test_fixture", "attribution": "fixture"})
    p = td / "datasets.json"; p.write_text(json.dumps(reg)); return p


def write_verification(td: Path, files=None, ds="DS-T01", repo="fixture-owner/fixture", licence="CC-BY-4.0", **over):
    rec = {"dataset_id": ds, "repo_id": repo, "revision": "a" * 40, "publisher_observed": repo.split("/")[0], "licence_observed": licence,
           "licence_text_sha256": "b" * 64, "card_sha256": "c" * 64, "files": files, "approved_by": "owner", "approved_at": 0}
    rec.update(over)
    p = td / "state" / "verifications" / f"{ds}.json"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(rec)); return rec


def synthetic_trades(path: Path, n_mints=60, seed=7, start=1_760_486_400.0, hours=6.0):
    """Constant-product bonding-curve trades for n_mints launches; includes failed trades, wash pairs and a few
    repeat wallets. Column names follow the DS-004 profile's first candidates."""
    import pyarrow as pa, pyarrow.parquet as pq
    rng = random.Random(seed); rows = {k: [] for k in ("block_time", "slot", "idx", "venue", "failed", "mint", "wallet", "side", "sol_lamports",
                                                       "token_amount", "virtual_sol_reserves", "virtual_token_reserves", "fee_lamports", "tip_lamports")}
    smart = [f"SMART{i}" for i in range(8)]; crowd = [f"W{i}" for i in range(4000)]
    for m in range(n_mints):
        mint = f"MINT{m:04d}"; t = start + rng.uniform(0, hours * 3600 * 0.85)
        vs, vt = 30e9, 1.073e15; quality = rng.random()
        for k in range(rng.randint(20, 400)):
            t += rng.expovariate(1 / 4.0)
            buy = rng.random() < (0.55 + 0.25 * quality - 0.003 * k * (1 - quality))
            w = rng.choice(smart) if rng.random() < 0.05 * quality else rng.choice(crowd[: 50 + int(3000 * quality)])
            failed = rng.random() < 0.3
            sol = int(rng.lognormvariate(math.log(0.3e9), 1.0))
            if buy:
                tok = int(vt - vs * vt / (vs + sol))
            else:
                tok = int(min(vt * 0.01, rng.lognormvariate(math.log(5e12), 1.0))); sol = int(vs - vs * vt / (vt + tok))
            if not failed:
                if buy: vs += sol; vt -= tok
                else: vs -= sol; vt += tok
            for col, val in (("block_time", t), ("slot", int(t * 2.5)), ("idx", k), ("venue", "pumpfun_curve"), ("failed", failed), ("mint", mint),
                             ("wallet", w), ("side", "buy" if buy else "sell"), ("sol_lamports", sol), ("token_amount", tok),
                             ("virtual_sol_reserves", int(vs)), ("virtual_token_reserves", int(vt)), ("fee_lamports", 5000), ("tip_lamports", rng.choice([0, 0, 10000, 100000]))):
                rows[col].append(val)
    tbl = pa.table(rows).sort_by("block_time")
    pq.write_table(tbl, path)
    return hashlib.sha256(path.read_bytes()).hexdigest(), tbl.num_rows
