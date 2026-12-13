import json, os, shutil, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from foundry import evidence, gate, ingest  # noqa: E402
from tests import helpers as H  # noqa: E402


class RegisterGate(unittest.TestCase):
    def test_unknown_dataset_and_workflow_denied(self):
        self.assertFalse(gate.decide("DS-999", "discovery").allowed)
        self.assertFalse(gate.decide("DS-004", "sell_data").allowed)

    def test_ds001_held_for_licence_conflict(self):
        for wf in ("download", "internal_research", "experiment_campaign", "publish_aggregates"):
            d = gate.decide("DS-001", wf); self.assertFalse(d.allowed); self.assertIn("hold", d.reasons[0])
        self.assertTrue(gate.decide("DS-001", "discovery").allowed)

    def test_ds002_not_approved_by_paper_only(self):
        for wf in ("internal_research", "experiment_campaign", "derived_private"):
            d = gate.decide("DS-002", wf); self.assertFalse(d.allowed); self.assertIn("Non-commercial", d.reasons[0])
        self.assertIn("denied", gate.decide("DS-002", "business_use").reasons[0])

    def test_ds005_cannot_enter_strategy_campaigns(self):
        self.assertIn("denied", gate.decide("DS-005", "experiment_campaign").reasons[0])

    def test_ds003_ds004_require_owner_verification(self):
        td = H.temp_env()
        for ds in ("DS-003", "DS-004"):
            self.assertTrue(gate.decide(ds, "discovery", state=td / "state").allowed)
            d = gate.decide(ds, "internal_research", state=td / "state")
            self.assertFalse(d.allowed); self.assertIn("no source verification", d.reasons[0])
            self.assertFalse(gate.decide(ds, "download", state=td / "state").allowed)

    def test_raw_redistribution_always_denied(self):
        for ds in ("DS-003", "DS-004", "DS-005"):
            self.assertFalse(gate.decide(ds, "redistribute_raw").allowed)

    def test_restricted_providers_aggregates_not_public(self):
        for ds in ("DS-020", "DS-022", "DS-023", "DS-024", "DS-026", "DS-027"):
            self.assertFalse(gate.decide(ds, "publish_aggregates").allowed)

    def test_verification_checks(self):
        td = H.temp_env(); reg = H.register_with_fixture(td)
        st = td / "state"; files = [{"path": "x.parquet", "sha256": "d" * 64}]
        H.write_verification(td, files)
        self.assertTrue(gate.decide("DS-T01", "internal_research", register=reg, state=st).allowed)
        for over, word in (({"licence_observed": "MIT"}, "does not match"), ({"revision": "main"}, "pinned"),
                           ({"approved_by": "openclaw"}, "owner"), ({"repo_id": "mirror/fixture"}, "register original"),
                           ({"publisher_observed": "someone"}, "publisher"), ({"files": []}, "manifest")):
            H.write_verification(td, **dict({'files': files}, **over))
            d = gate.decide("DS-T01", "internal_research", register=reg, state=st)
            self.assertFalse(d.allowed, over); self.assertTrue(any(word in r for r in d.reasons), (over, d.reasons))

    def test_attribution_obligation(self):
        td = H.temp_env(); reg = H.register_with_fixture(td); H.write_verification(td, [{"path": "x.parquet", "sha256": "d" * 64}])
        d = gate.decide("DS-T01", "publish_aggregates", register=reg, state=td / "state")
        self.assertTrue(any(o.startswith("attribution") for o in d.obligations)); self.assertTrue(any("aggregates only" in o for o in d.obligations))

    def test_private_store_outside_git(self):
        repo_dir = H.temp_env() / "repo"; (repo_dir / ".git").mkdir(parents=True)
        with self.assertRaises(gate.GateDenied): gate.assert_private_store(repo_dir / "data")


class Evidence(unittest.TestCase):
    def rec(self, **kw):
        base = dict(source={"dataset_id": "DS-004", "revision": "a" * 40, "file": "f"}, licence_id="CC-BY-4.0", payload={"x": 1},
                    pit_class="DERIVED_FROM_EVENT_TIME", ingestion_time=10, latency_s=2.0)
        base.update(kw); return evidence.make("solana", "M", "trade", 100.0, **base)

    def test_derivable_time_and_feature_rule(self):
        r = self.rec(); self.assertEqual(r["derivable_time"], 102.0)
        self.assertFalse(evidence.usable_as_feature(r, 101.9)); self.assertTrue(evidence.usable_as_feature(r, 102.0))

    def test_reconstructed_never_a_feature(self):
        r = self.rec(pit_class="RECONSTRUCTED_EX_POST"); self.assertIsNone(r["derivable_time"])
        self.assertFalse(evidence.usable_as_feature(r, 1e12))

    def test_observed_requires_observation_time(self):
        with self.assertRaises(evidence.EvidenceError): self.rec(pit_class="OBSERVED_PIT")
        self.assertEqual(self.rec(pit_class="OBSERVED_PIT", observation_time=130)["derivable_time"], 130)

    def test_tamper_and_unknown_values_rejected(self):
        r = self.rec(); r["payload"]["x"] = 2
        with self.assertRaises(evidence.EvidenceError): evidence.validate(r)
        with self.assertRaises(evidence.EvidenceError): self.rec(quality_flags=["LOOKS_FINE"])


class Ingestion(unittest.TestCase):
    def setUp(self):
        self.td = H.temp_env(); self.reg = H.register_with_fixture(self.td); self.st = self.td / "state"; self.data = self.td / "data"
        self.f = self.data / "DS-T01" / "trades.parquet"; self.f.parent.mkdir(parents=True)
        self.sha, self.n = H.synthetic_trades(self.f, n_mints=12)
        H.write_verification(self.td, [{"path": "DS-T01/trades.parquet", "sha256": self.sha}])
        prof = json.loads((H.ROOT / "registry" / "profiles" / "ds004_trades.json").read_text()); prof["dataset_id"] = "*"
        (H.ROOT / "registry" / "profiles" / "test_any.json").write_text(json.dumps(prof))

    def tearDown(self):
        (H.ROOT / "registry" / "profiles" / "test_any.json").unlink(missing_ok=True); shutil.rmtree(self.td, ignore_errors=True)

    def run_ingest(self, path=None, **kw):
        return ingest.ingest_file("DS-T01", path or self.f, "parquet", "test_any", self.data / "norm" / "DS-T01",
                                  register=self.reg, state=self.st, data_root=self.data, **kw)

    def test_ingest_ok_and_bounded(self):
        r = self.run_ingest()
        self.assertTrue(r["ok"], r); self.assertEqual(r["rows"], self.n); self.assertTrue((self.data / "norm" / "DS-T01" / "INGEST_MANIFEST.json").is_file())
        self.assertIn("v_sol_reserves", [k for k, v in r["mapping"].items() if v])

    def test_manifest_path_relative_to_revision_dir(self):
        d = self.data / "DS-T01" / ("a" * 40) / "data"; d.mkdir(parents=True); g = d / "trades.parquet"; import shutil as _s; _s.copy(self.f, g)
        H.write_verification(self.td, [{"path": "data/trades.parquet", "sha256": self.sha}])
        self.assertTrue(self.run_ingest(g)["ok"])
        H.write_verification(self.td, [{"path": "other/trades.parquet", "sha256": self.sha}])
        with self.assertRaises(ingest.IngestError): self.run_ingest(g)

    def test_isolation_without_namespace(self):
        from unittest import mock
        with mock.patch.object(ingest, "_netns_available", return_value=False):
            r = self.run_ingest()
        self.assertTrue(r["ok"], r); self.assertEqual(r["network_isolation"], "seccomp"); self.assertFalse(r["network_namespace"])

    def test_worker_cannot_open_network_sockets(self):
        import subprocess
        code = ("import sys,importlib.util,socket;s=importlib.util.spec_from_file_location('sb',sys.argv[1]);m=importlib.util.module_from_spec(s);"
                "s.loader.exec_module(m);m.deny_network()\ntry:\n socket.socket(socket.AF_INET);print('OPEN')\nexcept PermissionError:print('DENIED')")
        out = subprocess.run([sys.executable, "-I", "-c", code, str(H.ROOT / "foundry" / "sandbox.py")], capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, "DENIED")

    def test_hash_not_in_manifest_refused(self):
        with open(self.f, "ab") as fh: fh.write(b"\0")
        with self.assertRaises(ingest.IngestError): self.run_ingest()

    def test_forbidden_containers_refused(self):
        for magic in (b"\x89HDF\r\n\x1a\n", b"\x80\x04\x95", b"PK\x03\x04", b"#!/bin/sh\n"):
            bad = self.data / "DS-T01" / "bad.parquet"; bad.write_bytes(magic + b"x" * 100)
            H.write_verification(self.td, [{"path": "DS-T01/bad.parquet", "sha256": ingest.sha256(bad)}])
            with self.assertRaises(ingest.IngestError): self.run_ingest(bad)

    def test_outside_store_and_symlink_refused(self):
        outside = self.td / "outside.parquet"; shutil.copy(self.f, outside)
        with self.assertRaises(ingest.IngestError): self.run_ingest(outside)
        link = self.data / "DS-T01" / "link.parquet"; link.symlink_to(self.f)
        with self.assertRaises(ingest.IngestError): self.run_ingest(link)

    def test_row_cap_enforced(self):
        r = self.run_ingest(limits={"max_rows": 100, "batch_rows": 50}); self.assertFalse(r["ok"]); self.assertIn("row cap", r["error"])

    def test_restricted_dataset_cannot_ingest(self):
        with self.assertRaises(gate.GateDenied):
            ingest.ingest_file("DS-002", self.f, "parquet", "test_any", self.data / "n2", state=self.st, data_root=self.data)
        with self.assertRaises(gate.GateDenied):
            ingest.ingest_file("DS-001", self.f, "parquet", "test_any", self.data / "n2", state=self.st, data_root=self.data)

    def test_missing_required_column_fails_closed(self):
        import pyarrow as pa, pyarrow.parquet as pq
        t = pq.read_table(self.f).drop_columns(["wallet"]); p = self.data / "DS-T01" / "nowallet.parquet"; pq.write_table(t, p)
        H.write_verification(self.td, [{"path": "DS-T01/nowallet.parquet", "sha256": ingest.sha256(p)}])
        r = self.run_ingest(p); self.assertFalse(r["ok"]); self.assertIn("wallet", r["missing"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
