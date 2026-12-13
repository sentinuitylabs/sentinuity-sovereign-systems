import builtins, json, os, stat, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis_core import config, discovery, state  # noqa: E402
from genesis_core.adapters import Unsupported  # noqa: E402
from genesis_core.adapters.linux import UbuntuAdapter  # noqa: E402
from genesis_core.adapters.macos import MacAdapter  # noqa: E402
from genesis_core.adapters.windows import WindowsAdapter  # noqa: E402


def walk_to(st, name):
    st.os = "ubuntu"; st.consent_local_checks = True; st.discovery = [{"check": "os"}]; st.profile = "research"; st.providers = {"helius": {"later": True}}
    while state.STAGES[st.stage] != name: st.next()


class Wizard(unittest.TestCase):
    def test_required_fields_block(self):
        st = state.WizardState()
        with self.assertRaises(state.StageError): st.next()
        st.os = "ubuntu"; st.next(); self.assertEqual(st.progress()["name"], "privacy")
        with self.assertRaises(state.StageError): st.next()

    def test_review_needs_explicit_install(self):
        st = state.WizardState(); walk_to(st, "review")
        with self.assertRaises(state.StageError): st.next()
        st.start_install(); self.assertEqual(state.STAGES[st.stage], "install")
        with self.assertRaises(state.StageError): st.back()

    def test_paid_fallback_cannot_pass(self):
        st = state.WizardState(); walk_to(st, "council"); st.council = "nvidia"; st.council_limits["paid_fallback"] = True
        with self.assertRaises(state.StageError): st.next()

    def test_save_resume_without_secrets_and_interrupted_install(self):
        st = state.WizardState(); walk_to(st, "review"); st.start_install()
        p = os.path.join(tempfile.mkdtemp(), "s.json"); st.save(p)
        self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)
        r = state.WizardState.resume(p); self.assertEqual(state.STAGES[r.stage], "review"); self.assertFalse(r.install_started)
        self.assertNotIn("HELIUS_RPC_URL", Path(p).read_text())

    def test_explore_needs_no_provider(self):
        st = state.WizardState(); st.os = "windows"; st.consent_local_checks = True; st.discovery = [1]; st.profile = "explore"
        while state.STAGES[st.stage] != "council": st.next()


class Config(unittest.TestCase):
    def test_example_is_blank_for_secrets(self):
        ex = config.env_example()
        for v in config.registry()["variables"]:
            line = next(l for l in ex.splitlines() if l.startswith(v["name"] + "="))
            if v["secret"]: self.assertEqual(line, v["name"] + "=")
        self.assertIn("SENTINUITY_COUNCIL_PAID_FALLBACK=0", ex)

    def test_private_env_permissions_and_validation(self):
        p = os.path.join(tempfile.mkdtemp(), "cfg", ".env")
        config.write_private_env(p, {"HELIUS_RPC_URL": "https://mainnet.helius-rpc.com/?api-key=DEMO1234", "JUPITER_API_KEY": "DEMOKEY123"})
        self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)
        for bad in ({"HELIUS_RPC_URL": "http://insecure"}, {"UNKNOWN": "x"}, {"SENTINUITY_COUNCIL_PAID_FALLBACK": "1"}, {"JUPITER_API_KEY": "short"}):
            with self.assertRaises(ValueError): config.write_private_env(p, bad)

    def test_redaction(self):
        r = config.redacted({"HELIUS_RPC_URL": "https://x/?api-key=SECRET", "NVIDIA_NIM_BASE_URL": "https://integrate.api.nvidia.com/v1"})
        self.assertNotIn("SECRET", json.dumps(r)); self.assertEqual(r["HELIUS_RPC_URL"], "<set>")

    def test_registry_has_no_wallet_or_signing_variables(self):
        names = " ".join(v["name"] for v in config.registry()["variables"])
        for w in ("PRIVATE", "SEED", "MNEMONIC", "WALLET_KEY", "SIGN"): self.assertNotIn(w, names)


class Discovery(unittest.TestCase):
    def test_consent_required(self):
        with self.assertRaises(PermissionError): discovery.discover("/tmp/x", consent_local=False)

    def test_reads_nothing_personal(self):
        opened = []; real = builtins.open
        def spy(f, *a, **k): opened.append(str(f)); return real(f, *a, **k)
        builtins.open = spy
        try: out = discovery.discover(os.path.join(tempfile.mkdtemp(), "app"), run=lambda *a, **k: type("R", (), {"stdout": "'nothing'"})())
        finally: builtins.open = real
        self.assertTrue(all(p == "/proc/meminfo" for p in opened), opened)
        keys = {o["check"] for o in out}; self.assertIn("port_8792_free", keys); self.assertIn("free_storage_gb", keys)
        self.assertEqual(next(o for o in out if o["check"] == "network")["value"], "not checked (no consent)")


class Adapters(unittest.TestCase):
    def test_unimplemented_platforms_say_so(self):
        for A in (WindowsAdapter, MacAdapter):
            with self.assertRaises(Unsupported): A().check_prereqs()

    def test_mac_disables_isolation_dependent_modules(self):
        c = MacAdapter().capabilities(); self.assertFalse(c["foundry_ingestion"]); self.assertFalse(c["research_scouts"])
        self.assertFalse(c["paper_execution"]); self.assertFalse(c["live_execution"])
        self.assertTrue(UbuntuAdapter().capabilities()["foundry_ingestion"])

    def test_ubuntu_paths_separate(self):
        p = UbuntuAdapter(home="/home/u").paths(); vals = [p[k] for k in ("app", "config", "data", "state", "cache")]
        self.assertEqual(len(set(vals)), 5)


if __name__ == "__main__": unittest.main()
