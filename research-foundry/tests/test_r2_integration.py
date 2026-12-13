"""SL101 R2: operations view, script exit status, no execution authority. Local simulated tests (fake systemd/curl)."""
import json, os, stat, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from foundry import continuity, lattice, permissions  # noqa: E402


def fake_home(active=False, session=None):
    h = Path(tempfile.mkdtemp()); t = h / ".local/state/sentinuity-telemetry"; t.mkdir(parents=True)
    (t / "snapshot.json").write_text(json.dumps({"at": time.time() - 5, "runtime": {"active": active}, "logs": {"http_429_lines": 281}}))
    (t / "public_status.json").write_text(json.dumps({"paper_positions_opened": 0, "paper_positions_open": 0}))
    r = h / ".local/state/sentinuity-research"; r.mkdir(parents=True)
    if session: (r / "session.json").write_text(json.dumps(session))
    return h


class Operations(unittest.TestCase):
    def ops(self, h, probe=lambda p: False):
        st = tempfile.mkdtemp()
        with mock.patch.object(continuity, "H", h), mock.patch.object(continuity, "TELEMETRY_SNAPSHOT", h / ".local/state/sentinuity-telemetry/snapshot.json"):
            return lattice.operations(state=st, probe=probe)

    def test_labels_and_authority(self):
        o = self.ops(fake_home())
        self.assertTrue(all(i["status"] in lattice.LABELS for i in o["items"]))
        self.assertEqual(o["authority"]["paper_execution"], "PROHIBITED"); self.assertEqual(o["authority"]["live_execution"], "PROHIBITED")
        by = {i["key"]: i["status"] for i in o["items"]}
        self.assertEqual(by["smartmoney"], "DISABLED"); self.assertEqual(by["openclaw"], "NOT CONNECTED"); self.assertEqual(by["app"], "NOT CONNECTED")
        self.assertEqual(o["provider"]["state"], "INACTIVE_ENGINE")

    def test_openclaw_port_open_is_unverified_not_online(self):
        o = self.ops(fake_home(), probe=lambda p: p == 18789)
        self.assertEqual({i["key"]: i["status"] for i in o["items"]}["openclaw"], "UNVERIFIED"); self.assertNotIn("openclaw", o["links"])  # local admin gateway: never linked

    def test_countdown_from_session(self):
        now = time.time()
        o = self.ops(fake_home(active=True, session={"mode": "market_observation", "state": "RUNNING", "until": now + 7200, "segments": [1]}))
        self.assertTrue(7100 < o["session"]["remaining_s"] <= 7200); self.assertEqual(o["positions"]["opened_reported"], 0)

    def test_links_local_only(self):
        o = self.ops(fake_home(), probe=lambda p: True)
        self.assertTrue(all(v.startswith("http://127.0.0.1:") for v in o["links"].values()))


class NoAuthority(unittest.TestCase):
    def test_agents_cannot_execute_or_reset(self):
        for role in ("scout_agent", "council_agent", "dashboard", "openclaw_observer", "hive_ops", "arena_worker"):
            for action in ("start_paper_execution", "live_trading", "reset_budget", "open_budget", "sign_transaction", "grant_authority", "read_private_key"):
                with self.assertRaises(Exception, msg=f"{role}:{action}"):
                    permissions.check(role, action, audit_dir=tempfile.mkdtemp())

    def test_openclaw_observer_read_only(self):
        a = tempfile.mkdtemp(); self.assertTrue(permissions.check("openclaw_observer", "read_status", audit_dir=a))
        for action in ("run_scout", "emit_event", "run_experiment", "modify_protected_path"):
            with self.assertRaises(permissions.PermissionDenied): permissions.check("openclaw_observer", action, audit_dir=a)
        with self.assertRaises(permissions.PermissionDenied):
            permissions.check("owner", "read_status", source="external_content", audit_dir=a)

    def test_no_writes_outside_foundry_state(self):
        src = "\n".join(p.read_text() for p in (ROOT / "foundry").glob("*.py"))
        import re
        for rx in (r"OWNER_ACK\.json\"\)\.write", r"EXPOSURE_RECONCILED\.json\"\)\.write", r"UNRESOLVED_EXPOSURE\"\)\.unlink", r"open\([^)]*owner\.key",
                   r"read_text\([^)]*owner\.key", r"\"systemctl\", \"--user\", \"(stop|kill|restart)", r"(run|Popen|call|check_output)\([^)]*(EMERGENCY_STOP|RECOVER_RUN)"):
            self.assertIsNone(re.search(rx, src), rx)


def mkbin(d, name, body):
    p = d / name; p.write_text("#!/bin/sh\n" + body + "\n"); p.chmod(p.stat().st_mode | stat.S_IEXEC); return p


class Scripts(unittest.TestCase):
    def env(self, foundry_body, sysrun="true", active=None, curl="exit 0"):
        d = Path(tempfile.mkdtemp()); h = d / "home"; (h / ".local/bin").mkdir(parents=True)
        b = d / "bin"; b.mkdir(); log = d / "calls.log"
        mkbin(h / ".local/bin", "sentinuity-foundry", foundry_body)
        started = d / "started"; started.write_text("")
        mkbin(b, "systemd-run", f'echo "run $*" >> {log}; {sysrun}; rc=$?; [ $rc = 0 ] && echo "$*" | sed -n "s/.*--unit=\\([^ ]*\\).*/\\1/p" >> {started}; exit $rc')
        # is-active: a unit is active only if this test started it (stateful fake), unless overridden
        act = active or f'u=""; for a in "$@"; do u="$a"; done; grep -qx "$u" {started}'
        mkbin(b, "systemctl", f'echo "ctl $*" >> {log}; case "$*" in *is-active*) {act};; *show*) echo 52428800;; *) exit 0;; esac')
        mkbin(b, "curl", curl); mkbin(b, "sleep", "exit 0")
        lib = h / ".local/lib/sentinuity-foundry/venv/bin"; lib.mkdir(parents=True); os.symlink(sys.executable, lib / "python")
        return {"HOME": str(h), "PATH": f"{b}:/usr/bin:/bin"}, log, h

    def run_sh(self, name, env, *a):
        return subprocess.run(["bash", str(ROOT / "kit" / name), *a], env=env, capture_output=True, text=True, timeout=60)

    def test_overnight_blocked_exit_nonzero_and_stops_recorder(self):
        env, log, h = self.env('case "$1" in prelaunch) exit 4;; *) exit 0;; esac')
        jobs = h / ".local/state/sentinuity-foundry/jobs"; jobs.mkdir(parents=True)
        (jobs / "overnight-evidence.json").write_text(json.dumps({"heartbeat": time.time(), "phase": "waiting_for_observation_session"}))
        r = self.run_sh("OVERNIGHT_10H.sh", env)
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr); self.assertIn("BLOCKED", r.stdout)
        self.assertIn("stop sentinuity-foundry-evidence-night", log.read_text())

    def test_failed_required_start_cleans_up_only_own_units(self):
        env, log, h = self.env("exit 0", sysrun='case "$*" in *lattice*) false;; *) true;; esac')
        r = self.run_sh("OVERNIGHT_10H.sh", env); self.assertEqual(r.returncode, 1)
        calls = log.read_text(); self.assertNotIn("r3-", calls); self.assertNotIn("sentinuity-telemetry", calls)

    def test_optional_scout_failure_tolerated_foundry_only(self):
        env, log, h = self.env("exit 0", sysrun='case "$*" in *scouts*) false;; *) true;; esac')
        r = self.run_sh("OVERNIGHT_10H.sh", env, "--foundry-only")
        self.assertEqual(r.returncode, 0, r.stdout); self.assertIn("optional scouts not started", r.stdout)

    def test_unhealthy_lattice_fails(self):
        env, log, h = self.env("exit 0", curl="exit 7")
        r = self.run_sh("OVERNIGHT_10H.sh", env, "--foundry-only"); self.assertEqual(r.returncode, 1); self.assertIn("NOT HEALTHY", r.stdout)

    def test_verify_wait_and_fail_exit_codes(self):
        env, _, _ = self.env('case "$1" in pressure) echo \'{"yield": true, "reasons": ["provider UNKNOWN"]}\';; esac')
        self.assertEqual(self.run_sh("VERIFY_SL101.sh", env).returncode, 2)
        env, _, _ = self.env('case "$1" in pressure) exit 1;; esac')
        self.assertEqual(self.run_sh("VERIFY_SL101.sh", env).returncode, 1)
        env, _, h = self.env('case "$1" in pressure) echo \'{"yield": false}\';; esac')
        cur = h / ".local/lib/sentinuity-foundry/current/tests"; cur.mkdir(parents=True)
        (cur / "test_x.py").write_text("import unittest\nclass T(unittest.TestCase):\n def test_f(self): self.fail('x')\n")
        r = self.run_sh("VERIFY_SL101.sh", env); self.assertEqual(r.returncode, 1, r.stdout); self.assertIn("FAIL: installed test suite", r.stdout)


if __name__ == "__main__":
    unittest.main()
