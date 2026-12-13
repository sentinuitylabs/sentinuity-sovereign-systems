import importlib.util, sqlite3, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
def load(n):
    s = importlib.util.spec_from_file_location(n, HERE / f"{n}.py"); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
F, Hv = load("hive_feed"), load("hive")

class Feed(unittest.TestCase):
    def test_session_lifecycle_real_transitions_only(self):
        s = {"mode": "market_observation", "state": "RUNNING", "started": 1765633535, "updated": 1000, "segments": []}
        ev, c = F.plan({}, 1001, s, [], True); self.assertEqual([e["kind"] for e in ev], ["state", "heartbeat"])
        ev, c = F.plan(c, 1050, s, [], True); self.assertEqual(ev, [], "no transition, heartbeat throttled -> nothing")
        s["segments"].append({"run_id": "sl65-notrade-OBS-20261212T233535", "rc": 0, "stop_verified": True})
        ev, c = F.plan(c, 1200, s, [], True); self.assertEqual([e["kind"] for e in ev], ["evidence", "heartbeat"])
        s["segments"].append({"run_id": "sl65-notrade-OBS-20261213T013549", "rc": 1, "stop_verified": True}); s.update(state="ENDED", end_reason="segment_failed rc=1 (sl65-notrade-OBS-20261213T013549)")
        ev, c = F.plan(c, 1300, s, [], False); self.assertEqual([(e["kind"], e["state"]) for e in ev], [("evidence", "working"), ("state", "failed")])
        ev, c = F.plan(c, 1400, s, [], False); self.assertEqual(ev, [])

    def test_no_heartbeat_without_live_unit_or_fresh_file(self):
        s = {"state": "RUNNING", "started": 5, "updated": 0, "segments": []}
        ev, _ = F.plan({}, 2000, s, [], False); self.assertNotIn("heartbeat", [e["kind"] for e in ev])
        ev, _ = F.plan({}, 2000, s, [], True); self.assertNotIn("heartbeat", [e["kind"] for e in ev], "stale session file -> no heartbeat")

    def test_missing_evidence_emits_nothing(self):
        self.assertEqual(F.plan({}, 1, None, [], True)[0], [])

    def test_labels_accepted_by_hive_and_written(self):
        db = Path(tempfile.mkdtemp()) / "e.sqlite3"
        s = {"mode": "market_observation", "state": "ENDED", "started": 1765633535, "end_reason": "time_reached", "segments": [{"run_id": "x y/z", "rc": 0}]}
        j = [{"job_id": "overnight-evidence", "status": "DONE", "started_at": 1765633000, "terminal_state": "SESSION_ENDED: segment_failed rc=1 (sl65-notrade-OBS-20261213T013549)"}]
        ev, _ = F.plan({}, 9, s, j, False)
        for e in ev: Hv.add(db, e["task"], e["actor"], e["kind"], e["state"], e["category"], e["ref"])
        snap = Hv.snapshot(db); self.assertEqual({t["state"] for t in snap["tasks"]}, {"done"}); self.assertEqual(len(snap["recent"]), len(ev))

if __name__ == "__main__": unittest.main()
