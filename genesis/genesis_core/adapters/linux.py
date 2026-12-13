"""Ubuntu adapter (reuses the reviewed native stack: systemd user units, venv, seccomp ingestion sandbox)."""
from __future__ import annotations
import os, shutil
from .base import Adapter, Unsupported


class UbuntuAdapter(Adapter):
    name = "ubuntu"; isolation = "linux-full"
    def __init__(self, home=None): self.h = home or os.path.expanduser("~")
    def paths(self):
        h = self.h; x = lambda env, d: os.environ.get(env, os.path.join(h, d))
        return {"app": os.path.join(h, ".local/lib/sentinuity"), "config": os.path.join(x("XDG_CONFIG_HOME", ".config"), "sentinuity"),
                "data": os.path.join(x("XDG_DATA_HOME", ".local/share"), "sentinuity"), "state": os.path.join(x("XDG_STATE_HOME", ".local/state"), "sentinuity"),
                "cache": os.path.join(x("XDG_CACHE_HOME", ".cache"), "sentinuity"), "secrets": "Secret Service (keyring) or 0600 file on headless systems"}
    def check_prereqs(self):
        return [{"check": "systemctl", "ok": bool(shutil.which("systemctl"))}, {"check": "python3", "ok": bool(shutil.which("python3"))}]
    def store_secret(self, name, value):
        try:
            import keyring  # optional dependency
            keyring.set_password("sentinuity", name, value); return "keyring"
        except Exception as e:  # noqa: BLE001
            raise Unsupported(f"no Secret Service available ({type(e).__name__}); Genesis will offer the 0600 private env file instead")
