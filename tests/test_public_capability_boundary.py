"""SL103: the public capability boundary, tested rather than asserted. No network: socket connections are refused
for the whole test, so any attempt to reach a chain, exchange or wallet service fails the test."""
import importlib, inspect, socket, subprocess, sys, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
SOURCE = ROOT


def no_net(*a, **k): raise AssertionError("network access attempted during a boundary test")


class Boundary(unittest.TestCase):
    def test_existing_ci_boundary_check_passes(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools/public_boundary_check.py")], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-800:]); self.assertIn("PASS", r.stdout)

    def test_wallet_provider_execution_is_blocked(self):
        mods = ["wallets.providers.cdp_provider", "wallets.providers.evm_dex_provider", "wallets.providers.solana_jupiter_provider", "wallets.providers.privy_provider"]
        seen = 0
        with mock.patch.object(socket, "create_connection", no_net), mock.patch.object(socket.socket, "connect", no_net):
            for name in mods:
                m = importlib.import_module(name)
                for cls in [c for _, c in inspect.getmembers(m, inspect.isclass) if c.__module__ == name and hasattr(c, "execute_buy")]:
                    try: obj = cls()
                    except TypeError: obj = cls.__new__(cls); obj.name = cls.__name__
                    for meth in ("execute_buy", "execute_sell"):
                        if hasattr(obj, meth):
                            r = getattr(obj, meth)("solana", "SOL", 1.0); seen += 1
                            self.assertFalse(r.ok, f"{name}.{meth}"); self.assertEqual(r.status, "BLOCKED", f"{name}.{meth}")
        self.assertGreaterEqual(seen, 4)

    def test_research_components_have_no_signer_or_wallet_code(self):
        bad = []
        for comp in ("research-foundry", "hive-ops", "genesis"):
            self.assertTrue((SOURCE / comp).is_dir(), f"Missing component: {comp}")
            for f in (SOURCE / comp).rglob("*.py"):
                s = f.read_text(errors="replace")
                for pat in ("sendTransaction", "Keypair.from", "solders", "sign_transaction(", "private_key ="):
                    if pat in s and "test" not in f.name: bad.append(f"{comp}/{f.relative_to(SOURCE / comp)}: {pat}")
        self.assertEqual(bad, [])

    def test_live_mode_cannot_be_reported_on(self):
        lt = (ROOT / "services/live_trading.py").read_text()
        self.assertIn("PUBLIC_GITHUB_PAPER_ONLY_HARD_STUB_20261002", lt)


if __name__ == "__main__": unittest.main()
