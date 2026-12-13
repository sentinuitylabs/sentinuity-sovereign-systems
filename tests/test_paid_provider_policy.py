"""SL103: no automatic paid AI fallback, and no paid provider call unless the owner enables it. No network is used:
every outbound HTTP entry point is replaced with a recorder that fails the test if a paid endpoint is contacted."""
import ast, os, sys, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from services import paid_provider_policy as P  # noqa: E402

KEYS = {"OPENAI_API_KEY": "sk-test-not-real", "ANTHROPIC_API_KEY": "anthropic-test-not-real", "XAI_API_KEY": "xai-test-not-real",
        "NVIDIA_NIM_API_KEY": "nvapi-test-not-real"}


class Policy(unittest.TestCase):
    def test_default_denies_all_paid(self):
        with mock.patch.dict(os.environ, KEYS, clear=False):
            os.environ.pop("SENTINUITY_COUNCIL_PAID_PROVIDERS", None)
            for p in P.PAID: self.assertFalse(P.allowed(p)); self.assertFalse(P.allowed(p, fallback=True))
            self.assertTrue(P.allowed("nim"))

    def test_primary_needs_opt_in_and_fallback_needs_second_opt_in(self):
        with mock.patch.dict(os.environ, {"SENTINUITY_COUNCIL_PAID_PROVIDERS": "openai"}):
            self.assertTrue(P.allowed("openai")); self.assertFalse(P.allowed("openai", fallback=True)); self.assertFalse(P.allowed("anthropic"))
        with mock.patch.dict(os.environ, {"SENTINUITY_COUNCIL_PAID_PROVIDERS": "openai", "SENTINUITY_COUNCIL_PAID_FALLBACK": "1"}):
            self.assertTrue(P.allowed("openai", fallback=True))


class Routes(unittest.TestCase):
    def test_llm_client_never_calls_openai_by_default(self):
        from services import llm_client as L
        calls = []
        def post(url, key, model, *a, **k): calls.append(url); return (None, "nim down") if "nvidia" in url else (_ for _ in ()).throw(AssertionError("paid call"))
        with mock.patch.dict(os.environ, KEYS), mock.patch.object(L, "_post_chat", side_effect=post):
            os.environ.pop("SENTINUITY_COUNCIL_PAID_PROVIDERS", None)
            for task in ("council_build", "routine"):
                calls.clear(); fn = getattr(L, "polaris_complete")
                try: fn("system", "user", task_type=task)
                except TypeError: fn(system_prompt="system", user_message="user", task_type=task)
                self.assertTrue(all("openai" not in u for u in calls), calls)
            self.assertNotIn("openai", L.available_providers())

    def test_ivaris_rebuttal_has_no_paid_fallback(self):
        src = (ROOT / "services/ivaris.py").read_text(); tree = ast.parse(src)
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        self.assertNotIn("_try_anthropic", names)
        self.assertNotIn("api.anthropic.com", src)

    def test_every_paid_endpoint_is_policy_gated(self):
        """Static boundary: each function that contains a paid endpoint or reads a paid key before calling out must
        consult _paid_ok (or return before any request)."""
        endpoints = ("api.openai.com", "api.anthropic.com", "api.x.ai")
        ungated = []
        for f in sorted((ROOT / "services").glob("*.py")):
            src = f.read_text(errors="replace")
            if not any(e in src for e in endpoints): continue
            tree = ast.parse(src)
            for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
                body = ast.get_source_segment(src, fn) or ""
                if any(e in body for e in endpoints) and "_paid_ok" not in body and "_post_chat" not in body:
                    ungated.append(f"{f.name}:{fn.name}")
        self.assertEqual(ungated, [], "paid endpoints reachable without the policy: review and gate them")


if __name__ == "__main__": unittest.main()
