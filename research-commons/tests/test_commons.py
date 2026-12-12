"""Research Commons tests: format validation, fail-closed data handling, network isolation, determinism,
reproducibility checks and the absence of order/signing code. Standard library only; no network."""
import contextlib
import io
import json
import re
import shutil
import socket
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from commons import fixtures, replay, schema  # noqa: E402
from commons.guard import NetworkBlocked, no_network  # noqa: E402
from commons.__main__ import main as _main  # noqa: E402


def main(argv):
    """Run the CLI quietly: negative tests deliberately print FAIL/REJECTED lines."""
    with contextlib.redirect_stdout(io.StringIO()):
        return _main(argv)

EX = HERE / "rulesets" / "examples" / "momentum-fresh-quotes.json"


def base():
    return json.loads(EX.read_text())


class Validation(unittest.TestCase):
    def bad(self, rs, words):
        with self.assertRaises(schema.RuleSetError) as c:
            schema.validate(rs)
        self.assertIn(words, str(c.exception))

    def test_examples_valid(self):
        for p in (HERE / "rulesets" / "examples").glob("*.json"):
            schema.load(p)

    def test_unknown_top_key_rejected(self):
        rs = base(); rs["live"] = True; self.bad(rs, "unknown top-level keys")

    def test_missing_key_rejected(self):
        rs = base(); del rs["falsification"]; self.bad(rs, "missing top-level keys")

    def test_unknown_feature_rejected(self):
        rs = base(); rs["entry"]["all"][0]["feature"] = "wallet_balance"; self.bad(rs, "unknown feature")

    def test_unknown_operator_rejected(self):
        rs = base(); rs["entry"]["all"][0]["op"] = "exec"; self.bad(rs, "unknown operator")

    def test_out_of_range_rejected(self):
        rs = base(); rs["exit"]["stop_loss_pct"] = 0; self.bad(rs, "between")
        rs = base(); rs["costs"]["slippage_bps"] = -1; self.bad(rs, "between")

    def test_bool_is_not_a_number(self):
        rs = base(); rs["exit"]["max_hold_bars"] = True; self.bad(rs, "must be a number")

    def test_extra_exit_key_rejected(self):
        rs = base(); rs["exit"]["leverage"] = 10; self.bad(rs, "unknown keys")

    def test_only_one_position(self):
        rs = base(); rs["max_open_positions"] = 5; self.bad(rs, "max_open_positions")

    def test_licence_must_match_repo(self):
        rs = base(); rs["licence"] = "proprietary"; self.bad(rs, "Apache-2.0")

    def test_nesting_limited(self):
        rs = base(); c = rs["entry"]["all"][0]
        rs["entry"] = {"all": [{"any": [{"all": [{"any": [c]}]}]}]}; self.bad(rs, "nested")

    def test_code_file_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "rule.py"; p.write_text("import os\n")
            with self.assertRaises(schema.RuleSetError): schema.load(p)

    def test_invalid_json_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "rule.json"; p.write_text("{not json")
            with self.assertRaises(schema.RuleSetError): schema.load(p)

    def test_cli_reports_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "rule.json"; rs = base(); rs["exit"]["take_profit_pct"] = 9999; p.write_text(json.dumps(rs))
            self.assertEqual(main(["validate", str(p)]), 2)


class Isolation(unittest.TestCase):
    def test_network_blocked_inside_guard(self):
        with no_network():
            with self.assertRaises(NetworkBlocked): socket.create_connection(("127.0.0.1", 9))
            with self.assertRaises(NetworkBlocked): socket.getaddrinfo("example.com", 443)
            s = socket.socket()
            try:
                with self.assertRaises(NetworkBlocked): s.connect(("127.0.0.1", 9))
            finally:
                s.close()
        self.assertIsNot(socket.socket.__name__, "_BlockedSocket")          # restored afterwards

    def test_replay_runs_under_guard(self):
        seen = {}
        orig = replay.no_network
        class Spy:
            def __enter__(self): seen["entered"] = True; self.cm = orig(); return self.cm.__enter__()
            def __exit__(self, *a): return self.cm.__exit__(*a)
        replay.no_network = Spy
        try: replay.run(EX)
        finally: replay.no_network = orig
        self.assertTrue(seen.get("entered"))

    def test_no_network_or_order_code_in_commons(self):
        """The engine imports nothing that can talk to the network or run programs, and contains no signing/order code."""
        forbidden_imports = re.compile(r"^\s*(?:import|from)\s+(?:requests|urllib|http|aiohttp|websocket|subprocess|ftplib|smtplib|asyncio|solana|solders|web3|ccxt)\b", re.M)
        signer = re.compile(r"(?i)private[_ ]?key|keypair|send_?transaction|sign_?transaction|place_?order|create_?order|seed[_ ]phrase|mnemonic")
        for p in (HERE / "commons").glob("*.py"):
            src = p.read_text()
            self.assertIsNone(forbidden_imports.search(src), p.name)
            self.assertIsNone(signer.search(src), p.name)


class Data(unittest.TestCase):
    def test_fixture_tamper_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "fx"; shutil.copytree(fixtures.ROOT, root)
            f = root / "SYN-A.csv"; f.write_bytes(f.read_bytes().replace(b"\n5,", b"\n5,9", 1))
            with self.assertRaises(fixtures.FixtureError): fixtures.load(root)

    def test_missing_fixture_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "fx"; shutil.copytree(fixtures.ROOT, root); (root / "SYN-C.csv").unlink()
            with self.assertRaises(fixtures.FixtureError): fixtures.load(root)

    def test_fixtures_regenerate_identically(self):
        with tempfile.TemporaryDirectory() as d:
            man = fixtures.generate(Path(d))
            self.assertEqual(man["markets"], json.loads((fixtures.ROOT / "MANIFEST.json").read_text())["markets"])

    def test_missing_data_never_trades(self):
        rows, _ = fixtures.load()
        rows = rows["SYN-A"]
        gaps = [i for i, r in enumerate(rows) if r["price"] is None]
        self.assertTrue(gaps, "fixture should contain missing bars")
        for i in gaps:
            f, why = replay._features(rows, i)
            self.assertIsNone(f); self.assertIn(why, ("missing_data", "warmup"))

    def test_entry_fills_on_next_bar_only(self):
        r = replay.run(EX)
        for t in r["trades"]:
            self.assertEqual(t["entry_bar"], t["signal_bar"] + 1)
            self.assertGreater(t["exit_bar"], t["entry_bar"] - 1)

    def test_abstentions_recorded(self):
        r = replay.run(EX)
        self.assertGreater(r["abstentions"].get("missing_data", 0), 0)
        self.assertGreater(r["abstentions"].get("warmup", 0), 0)


class Reproducibility(unittest.TestCase):
    def test_deterministic(self):
        self.assertEqual(replay.run(EX)["digest"], replay.run(EX)["digest"])

    def test_committed_results_reproduce(self):
        self.assertEqual(main(["verify-all"]), 0)

    def test_hand_edited_result_detected(self):
        src = HERE / "results" / "examples" / "momentum-fresh-quotes.result.json"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.result.json"; r = json.loads(src.read_text())
            r["metrics"]["all"]["mean_return_pct"] = 12.5; p.write_text(json.dumps(r))
            self.assertEqual(main(["verify", str(p)]), 1)

    def test_recomputed_digest_but_wrong_numbers_detected(self):
        src = HERE / "results" / "examples" / "momentum-fresh-quotes.result.json"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.result.json"; r = json.loads(src.read_text())
            r["metrics"]["all"]["mean_return_pct"] = 12.5; r["digest"] = replay.digest(r); p.write_text(json.dumps(r))
            self.assertEqual(main(["verify", str(p)]), 1)

    def test_result_carries_disclaimer(self):
        self.assertIn("not a recommendation", replay.run(EX)["disclaimer"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
