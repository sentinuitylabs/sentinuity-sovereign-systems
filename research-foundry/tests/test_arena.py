import copy, json, shutil, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from foundry import arena, gate, ingest  # noqa: E402
from tests import helpers as H  # noqa: E402

SPEC = json.loads((H.ROOT / "campaigns" / "C-001-ds004-curve-selection-v1.json").read_text())


class ArenaCampaign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = H.temp_env(); cls.reg = H.register_with_fixture(cls.td); cls.st = cls.td / "state"; cls.data = cls.td / "data"
        f = cls.data / "DS-T01" / "trades.parquet"; f.parent.mkdir(parents=True)
        sha, cls.n = H.synthetic_trades(f, n_mints=80, hours=8)
        H.write_verification(cls.td, [{"path": "DS-T01/trades.parquet", "sha256": sha}])
        prof = json.loads((H.ROOT / "registry" / "profiles" / "ds004_trades.json").read_text()); prof["dataset_id"] = "*"
        (H.ROOT / "registry" / "profiles" / "test_any.json").write_text(json.dumps(prof))
        r = ingest.ingest_file("DS-T01", f, "parquet", "test_any", cls.data / "norm", register=cls.reg, state=cls.st, data_root=cls.data)
        assert r["ok"], r
        cls.spec = copy.deepcopy(SPEC); cls.spec["dataset_id"] = "DS-T01"; cls.spec["campaign_id"] = "T-arena"
        cls.spec["split"]["embargo_s"] = 600
        cls.res = arena.run(cls.spec, cls.td / "campaigns" / "T-arena", cls.data / "norm", register=cls.reg, state=cls.st, buckets=4)

    @classmethod
    def tearDownClass(cls):
        (H.ROOT / "registry" / "profiles" / "test_any.json").unlink(missing_ok=True); shutil.rmtree(cls.td, ignore_errors=True)

    def test_labelled_synthetic_not_evidence(self):
        self.assertIn("SYNTHETIC_TEST_FIXTURE", self.res["evidence_label"])
        self.assertIn("NONE", self.res["authority"])

    def test_blocked_strategies_reported_not_invented(self):
        self.assertEqual(set(self.res["blocked"]), {"S10-creator-history", "S11-funding-diversity"})
        self.assertNotIn("S10-creator-history", self.res["strategies"])

    def test_all_variants_reported_with_controls(self):
        self.assertEqual(self.res["multiple_testing"]["family_size"], 10)
        self.assertIn("S00-random-control", self.res["strategies"])
        self.assertGreater(self.res["strategies"]["S00-random-control"]["n"], 0)
        for sid, m in self.res["strategies"].items():
            self.assertIn("q_bh", m); self.assertIn("failed_fills", m); self.assertIn("exit_flags", m)

    def test_abstentions_counted(self):
        self.assertGreater(self.res["decisions"]["eligible"], 0)
        self.assertIsInstance(self.res["decisions"]["abstentions"], dict)
        d = {"event_time": [0, 1], "failed": [False, False], "side": ["buy", "buy"], "wallet": ["a", "b"], "sol_lamports": [1e9, 1e9],
             "token_amount": [1e12, 1e12], "v_sol_reserves": [31e9, 32e9], "v_token_reserves": [1e15, 1e15], "mint": ["M", "M"]}
        self.assertEqual(arena.decision_and_features(d, [0, 1], self.spec, arena.WalletBook([], 1.5))[1], "too_few_trades")
        d2 = dict(d, v_sol_reserves=[60e9, 61e9])
        self.assertEqual(arena.decision_and_features(d2, [0, 1], self.spec, arena.WalletBook([], 1.5))[1], "left_censored_launch_not_observed")
        d3 = dict(d, v_sol_reserves=[None, None])
        self.assertEqual(arena.decision_and_features(d3, [0, 1], self.spec, arena.WalletBook([], 1.5))[1], "missing_reserves")

    def test_deterministic_and_eval_frozen(self):
        again = arena.run(self.spec, self.td / "campaigns" / "T-arena", self.data / "norm", register=self.reg, state=self.st, buckets=4)
        self.assertEqual(again["digest"], self.res["digest"])
        self.assertTrue((self.td / "campaigns" / "T-arena" / "EVAL_SET.json").is_file())

    def test_spec_immutable_once_registered(self):
        s2 = copy.deepcopy(self.spec); s2["exit"]["take_profit_pct"] = 40
        with self.assertRaises(arena.ArenaError): arena.preregister(s2, self.td / "campaigns" / "T-arena")

    def test_fills_reconstructed_and_point_in_time(self):
        led = (self.td / "campaigns" / "T-arena" / "ledgers" / "S00-random-control.jsonl").read_text().splitlines()
        rows = [json.loads(l) for l in led]
        closed = [r for r in rows if r["status"] == "CLOSED"]
        self.assertTrue(closed); self.assertTrue(all(r["price_basis"] == "RECONSTRUCTED_FROM_TRADES" for r in closed))
        self.assertTrue(all(r["t_entry"] >= r["t_decision"] + self.spec["latency"]["execution_s"] - 1e-9 for r in rows))
        self.assertTrue(all(r["features"]["n_trades"] >= self.spec["decision"]["min_trades"] for r in rows))

    def test_features_ignore_future_trades(self):
        d = {"event_time": [0, 1, 2, 3, 100], "failed": [False] * 5, "side": ["buy"] * 5, "wallet": ["a", "b", "c", "d", "e"],
             "sol_lamports": [1e9] * 5, "token_amount": [1e12] * 5,
             "v_sol_reserves": [31e9, 32e9, 33e9, 34e9, 99e9], "v_token_reserves": [1e15] * 5, "mint": ["M"] * 5}
        sp = copy.deepcopy(self.spec); sp["decision"]["min_trades"] = 3
        book = arena.WalletBook([], 1.5)
        dd, why = arena.decision_and_features(d, [0, 1, 2, 3, 4], sp, book)
        self.assertIsNone(why); self.assertEqual(dd["features"]["n_trades"], 3)          # trades at t=3 (not yet propagated) and t=100 excluded
        self.assertAlmostEqual(dd["features"]["curve_progress"], (33e9 - 30e9) / 85e9)

    def test_wallet_book_point_in_time(self):
        b = arena.WalletBook([(10, "w", 0.5), (20, "w", 0.5), (30, "w", 0.5)], latency_s=1.0)
        self.assertFalse(b.is_smart("w", 30.5)); self.assertTrue(b.is_smart("w", 31.0))

    def test_wallet_evidence_from_bucket_cache(self):
        from foundry import wallets
        files = sorted((self.data / "_arena_buckets_T-arena").glob("bucket-*.parquet"))
        self.assertTrue(files)
        res = wallets.analyse(files, min_closes=2, min_shared=2)
        self.assertGreater(res["wallets_with_closes"], 0)
        self.assertEqual(res["funding_relationships"]["status"], "BLOCKED")
        for q in res["quality_top"]: self.assertIn(q["uncertainty"], ("high", "medium", "lower"))

    def test_restricted_dataset_campaign_refused(self):
        s = copy.deepcopy(SPEC); s["campaign_id"] = "T-ds002"; s["dataset_id"] = "DS-002"
        with self.assertRaises(gate.GateDenied): arena.run(s, self.td / "campaigns" / "T-ds002", self.data / "norm", state=self.st)

    def test_spec_validation(self):
        s = copy.deepcopy(SPEC); s["strategies"] = [x for x in s["strategies"] if x["kind"] != "random"]
        with self.assertRaises(arena.ArenaError): arena.validate_spec(s)
        s = copy.deepcopy(SPEC); s["strategies"][2]["entry"] = {"feature": "future_return", "op": ">", "value": 0}
        with self.assertRaises(arena.ArenaError): arena.validate_spec(s)


if __name__ == "__main__":
    unittest.main(verbosity=2)
