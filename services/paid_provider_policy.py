"""SL103: paid AI provider policy. Default: no paid provider is ever called, as primary or as fallback.

Having an API key in the environment is NOT consent to spend. A paid provider is used only if the owner lists it in
SENTINUITY_COUNCIL_PAID_PROVIDERS (comma-separated, e.g. "openai"). Switching to a paid provider AFTER a free one failed
(automatic paid fallback) additionally needs SENTINUITY_COUNCIL_PAID_FALLBACK=1. Other provider routes (including NVIDIA NIM and local models) are outside this paid-provider allowlist;
provider charges and terms may change. Role identities (IVARIS, NUGGET, FORGE, FAST, VISION, POLARIS) are unchanged.
"""
from __future__ import annotations
import os

PAID = frozenset({"openai", "anthropic", "xai", "gemini", "deepseek", "mistral"})


def enabled_paid() -> set:
    return {p.strip().lower() for p in os.getenv("SENTINUITY_COUNCIL_PAID_PROVIDERS", "").split(",") if p.strip()}


def allowed(provider: str, fallback: bool = False) -> bool:
    p = (provider or "").strip().lower()
    if p not in PAID:
        return True
    if p not in enabled_paid():
        return False
    if fallback and os.getenv("SENTINUITY_COUNCIL_PAID_FALLBACK", "0").strip() != "1":
        return False
    return True
