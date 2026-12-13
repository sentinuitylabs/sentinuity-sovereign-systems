import json, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from foundry import overnight  # noqa: E402

GATES_OK = lambda: {"status": "ok", "ok": True, "words": [], "lines": ["PASS G01 not root", "PASS G10 nothing else running", "PASS G14 memory"]}


def home(inv="guard_died unresolved_exposure", marker=True, reconciled=None, ack=True, pnl="default", snap_age=5, session=None):
    h = Path(tempfile.mkdtemp()); d = h / "scratch" / "paper_obs_diag-20261211T154435"; d.mkdir(parents=True)
    if inv: (d / "INVARIANTS_FAILED").write_text(inv)
    if marker: (d / "UNRESOLVED_EXPOSURE").write_text("")
    if reconciled is not None: (d / "EXPOSURE_RECONCILED.json").write_text(reconciled)
    if ack: (d / "OWNER_ACK.json").write_text("{}")
    (d / "run.log").write_text(f"APPROVED_RUN_END mode=paper_research rid=paper-obs-diag-20261211T154435 launcher_rc=1 settle_rc=0 outcome=COMPLETED invariants_failed=[{inv}]\n")
    if pnl == "default":
        pnl = {"realised_pnl_from_simulated_executable_fills_usd": -4.074439, "headline_executable_realised_pnl_usd": None, "session_positions": 4,
               "verified_round_trips": 3, "fees_usd_total": 0.6, "unresolved_exposure": [{"position_id": 9912}], "positions_awaiting_executable_quotes": [{"position_id": 9912}]}
    if pnl == "malformed": (d / "paper_pnl.json").write_text("{not json")
    elif pnl is not None: (d / "paper_pnl.json").write_text(json.dumps(pnl))
    t = h / ".local/state/sentinuity-telemetry"; t.mkdir(parents=True)
    (t / "snapshot.json").write_text(json.dumps({"at": time.time() - snap_age, "runtime": {"active": False}, "logs": {"http_429_lines": 281},
                                                 "campaign": {"available": False, "why": "FileNotFoundError"}}))
    (t / "public_status.json").write_text(json.dumps({"paper_realised_pnl_usd": -16.948316, "run_active": False}))
    r = h / ".local/state/sentinuity-research"; r.mkdir(parents=True)
    (r / "session.json").write_text(json.dumps(session or {"mode": "market_observation", "state": "ENDED", "updated": time.time() - 3600}))
    return h


def run_ok(cmd, t=10):
    if cmd[:2] == ["gsettings", "get"]: return True, "'nothing'\n"
    if cmd[0] == "crontab": return False, ""
    return True, ""


def pre(h, runner=run_ok, gates=GATES_OK):
    with mock.patch.multiple(overnight, H=h, TELE=h / ".local/state/sentinuity-telemetry", RS=h / ".local/state/sentinuity-research",
                             APP=h / "noapp", TREE=h / "tree"), mock.patch.object(overnight, "_run", side_effect=runner), \
         mock.patch.object(overnight.continuity, "H", h):
        return overnight.prelaunch(gate_runner=gates)


def chk(r, name): return next(c for c in r["checks"] if c["check"] == name)


class Exposure(unittest.TestCase):
    def test_duplicate_record_unreconciled_blocks_without_contradiction(self):
        r = pre(home()); c = chk(r, "exposure of the last run")
        self.assertEqual(c["status"], "FAIL"); self.assertEqual(r["verdict"], "BLOCKED")
        self.assertNotIn("all positions", c["detail"]); self.assertIn("1 distinct record", c["detail"])
        recs = r["last_trading_run"]["exposure"]["records"]
        self.assertEqual(recs, [{"record": "9912", "classification": "DUPLICATE_IN_BOTH_LISTS (treated as OPEN)"}])

    def test_closed_unpriced_still_needs_reconciliation(self):
        r = pre(home(pnl={"unresolved_exposure": [], "positions_awaiting_executable_quotes": [{"position_id": 7}], "verified_round_trips": 3}))
        self.assertEqual(chk(r, "exposure of the last run")["status"], "FAIL")
        self.assertEqual(r["last_trading_run"]["exposure"]["records"][0]["classification"], "CLOSED_WITHOUT_VERIFIED_EXECUTABLE_PRICE")

    def test_missing_pnl_is_unknown_not_zero(self):
        r = pre(home(pnl=None)); c = chk(r, "exposure of the last run")
        self.assertEqual(c["status"], "UNKNOWN"); self.assertEqual(r["verdict"], "BLOCKED")
        self.assertEqual(r["last_trading_run"]["executable_evidence"], {"status": "MISSING"})

    def test_malformed_pnl_is_unknown(self):
        r = pre(home(pnl="malformed")); self.assertEqual(chk(r, "exposure of the last run")["status"], "UNKNOWN")

    def test_report_without_exposure_fields_is_unknown(self):
        r = pre(home(marker=False, pnl={"session_positions": 4})); self.assertEqual(chk(r, "exposure of the last run")["status"], "UNKNOWN")

    def test_valid_and_invalid_reconciliation(self):
        for bad in ("", "{}", "not json", json.dumps({"by": "owner", "records": [9912]})):
            self.assertEqual(chk(pre(home(reconciled=bad)), "exposure of the last run")["status"], "FAIL", bad)

    def _recon_home(self, **over):
        import hashlib
        h = home(); d = next((h / "scratch").glob("paper_obs_*")); (d / "recovery_result.json").write_text('{"position_id": 9912, "result": "CLOSED_AT_EXECUTABLE_QUOTE"}')
        hx = hashlib.sha256((d / "recovery_result.json").read_bytes()).hexdigest()
        obj = {"run_id": "paper-obs-diag-20261211T154435", "procedure": "RECOVER_RUN.sh",
               "positions": [{"position_id": 9912, "state": "CLOSED", "recovery_result": "CLOSED_AT_EXECUTABLE_QUOTE", "evidence_sha256": hx}],
               "evidence": {"recovery_result.json": hx}, "ledger_verify": {"ok": True}}
        for k, v in over.items():
            if v is None: obj.pop(k, None)
            else: obj[k] = v
        (d / "EXPOSURE_RECONCILED.json").write_text(json.dumps(obj)); return h, d

    def test_reconciliation_contract(self):
        h, d = self._recon_home(); r = pre(h); self.assertEqual(chk(r, "exposure of the last run")["status"], "PASS", chk(r, "exposure of the last run")["detail"])
        cases = {"unrelated run": {"run_id": "paper-obs-other"}, "unapproved procedure": {"procedure": "manual_edit"},
                 "record not covered": {"positions": [{"position_id": 1, "state": "CLOSED", "recovery_result": "x", "evidence_sha256": "0" * 64}]},
                 "still open": {"positions": [{"position_id": 9912, "state": "OPEN", "recovery_result": "x", "evidence_sha256": "0" * 64}]},
                 "wrong hash": {"evidence": {"recovery_result.json": "0" * 64}}, "outside folder": {"evidence": {"../x": "0" * 64}},
                 "no ledger verify": {"ledger_verify": None}, "ledger failed": {"ledger_verify": {"ok": False}}}
        for name, over in cases.items():
            h, d = self._recon_home(**over); c = chk(pre(h), "exposure of the last run")
            self.assertEqual(c["status"], "FAIL", name); self.assertIn("rejected", c["detail"], name)

    def test_tampered_evidence_after_reconciliation(self):
        h, d = self._recon_home(); (d / "recovery_result.json").write_text("{}")
        self.assertEqual(chk(pre(h), "exposure of the last run")["status"], "FAIL")

    def test_clear_requires_positive_evidence(self):
        r = pre(home(inv="", marker=False, pnl={"unresolved_exposure": [], "positions_awaiting_executable_quotes": []}))
        self.assertEqual(chk(r, "exposure of the last run")["status"], "PASS"); self.assertEqual(r["verdict"], "READY")

    def test_guard_died_classified_all_mode(self):
        r = pre(home()); inv = {i["code"]: i["blocks"] for i in r["last_trading_run"]["invariants"]}
        self.assertEqual(inv["guard_died"], "all"); self.assertIn("no survivors after the last run", [c["check"] for c in r["checks"]])

    def test_null_accounting_preserved(self):
        av = pre(home())["accounting_views"]
        self.assertEqual(av["engine_booked_simulated_pnl_usd"], -16.948316)
        self.assertIsNone(av["executable_quote_evidence"]["headline_executable_realised_pnl_usd"])
        self.assertEqual(av["executable_quote_evidence"]["realised_pnl_from_simulated_executable_fills_usd"], -4.074439)
        self.assertIn("UNAVAILABLE", av["campaign_accounting"]["status"])


class FailClosed(unittest.TestCase):
    def ok_home(self): return home(inv="", marker=False, pnl={"unresolved_exposure": [], "positions_awaiting_executable_quotes": []})

    def test_failed_process_inspection_blocks(self):
        def bad(cmd, t=10):
            return (False, "") if cmd[0] in ("ps", "systemctl") else run_ok(cmd)
        r = pre(self.ok_home(), runner=bad); self.assertEqual(chk(r, "no duplicate engine")["status"], "UNKNOWN"); self.assertEqual(r["verdict"], "BLOCKED")

    def test_missing_app_blocks(self):
        with mock.patch.object(overnight, "APP", Path("/nonexistent")):
            g = overnight._app_gates()
        r = pre(self.ok_home(), gates=lambda: g); self.assertEqual(chk(r, "app launch gates (observe)")["status"], "UNKNOWN"); self.assertEqual(r["verdict"], "BLOCKED")

    def test_gate_timeout_and_malformed_output_block(self):
        app = Path(tempfile.mkdtemp()); (app / "sentinuity_core.py").write_text("")
        with mock.patch.object(overnight, "APP", app):
            for out in ((False, ""), (True, "garbage"), (True, json.dumps({"ok": True, "words": [], "lines": []})), (True, json.dumps([1]))):
                with mock.patch.object(overnight, "_run", return_value=out):
                    g = overnight._app_gates()
                self.assertNotEqual(g["status"], "ok", out)
                self.assertEqual(pre(self.ok_home(), gates=lambda: g)["verdict"], "BLOCKED")

    def test_g10_refusal_flagged(self):
        g = lambda: {"status": "ok", "ok": False, "words": ["Something else is running."], "lines": ["PASS G01 x", "REFUSE G10 nothing else running"]}
        r = pre(self.ok_home(), gates=g); c = chk(r, "app launch gates (observe)")
        self.assertEqual(c["status"], "FAIL"); self.assertTrue(c["g10"])

    def test_running_session_is_duplicate(self):
        r = pre(home(inv="", marker=False, pnl={"unresolved_exposure": [], "positions_awaiting_executable_quotes": []},
                     session={"mode": "market_observation", "state": "RUNNING", "updated": time.time()}))
        self.assertEqual(chk(r, "no duplicate engine")["status"], "FAIL")

    def test_historical_429_does_not_block(self):
        r = pre(self.ok_home()); self.assertEqual(chk(r, "provider health")["status"], "PASS")
        self.assertIn("INACTIVE_ENGINE", chk(r, "provider health")["detail"])

    def test_memory_budget_text_matches_configured_caps(self):
        self.assertIn("800 MB", chk(pre(self.ok_home()), "memory headroom")["detail"])

    def test_prelaunch_writes_nothing_to_runtime(self):
        h = home(); before = sorted((str(p), p.stat().st_mtime_ns) for p in h.rglob("*")); pre(h)
        self.assertEqual(before, sorted((str(p), p.stat().st_mtime_ns) for p in h.rglob("*")))


class Recorder(unittest.TestCase):
    def setUp(self):
        self.h = home(); self.st = Path(tempfile.mkdtemp()); self.clock = [time.time()]

    def rec(self, session_seq, **kw):
        seq = iter(session_seq)
        def sleep(s):
            self.clock[0] += s
            try: (self.h / ".local/state/sentinuity-research/session.json").write_text(json.dumps(next(seq)))
            except StopIteration: pass
        with mock.patch.multiple(overnight, H=self.h, TELE=self.h / ".local/state/sentinuity-telemetry", RS=self.h / ".local/state/sentinuity-research"), \
             mock.patch.object(overnight.gate, "STATE", self.st), mock.patch.object(overnight.continuity.gate, "STATE", self.st), \
             mock.patch.object(overnight.events.gate, "STATE", self.st), mock.patch.object(overnight.continuity, "H", self.h):
            return overnight.record(sleep=sleep, now=lambda: self.clock[0], out_root=self.st / "o", **kw)

    def test_no_session_times_out(self):
        s = self.rec([], hours=10, wait_start_s=120, interval_s=600)
        self.assertEqual(s["terminal_state"], "NO_OBSERVATION_SESSION_STARTED_WITHIN_WAIT"); self.assertIsNone(s["bound_session"])

    def test_binds_to_session_and_stops_when_it_ends(self):
        t = self.clock[0]
        run = {"mode": "market_observation", "state": "RUNNING", "started": t + 30, "until": t + 30 + 3 * 3600, "segments": []}
        ended = dict(run, state="ENDED", end_reason="time_reached")
        s = self.rec([run] + [run] * 10 + [ended], hours=3, wait_start_s=600, interval_s=600)
        self.assertEqual(s["bound_session"]["until"], t + 30 + 3 * 3600); self.assertTrue(s["terminal_state"].startswith("SESSION_ENDED: time_reached"))
        self.assertGreater(s["samples"], 1)

    def test_bounded_by_until_plus_final_window(self):
        t = self.clock[0]
        run = {"mode": "market_observation", "state": "RUNNING", "started": t + 30, "until": t + 3600, "segments": []}
        s = self.rec([run] * 1000, hours=1, wait_start_s=600, interval_s=600, final_window_s=900)
        self.assertLessEqual(self.clock[0], t + 3600 + 900 + 600 + 1); self.assertTrue(s["terminal_state"].startswith("RECORDER_DEADLINE"))

    def test_old_session_not_bound(self):
        t = self.clock[0]
        old = {"mode": "market_observation", "state": "RUNNING", "started": t - 86400, "until": t + 60}
        (self.h / ".local/state/sentinuity-research/session.json").write_text(json.dumps(old))
        s = self.rec([old] * 5, hours=1, wait_start_s=120, interval_s=30)
        self.assertIsNone(s["bound_session"])


if __name__ == "__main__":
    unittest.main()
