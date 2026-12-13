"""Platform adapter interface. Every method either does its job or raises Unsupported with the reason: an unsupported
capability is reported as unavailable, never silently skipped or simulated."""
from __future__ import annotations


class Unsupported(RuntimeError):
    pass


class Adapter:
    name = "base"
    isolation = "none"          # "linux-full" (seccomp + namespaces), "process" (rlimits + egress allowlist only), "none"
    def paths(self) -> dict: raise Unsupported("paths")
    def check_prereqs(self) -> list: raise Unsupported("check_prereqs")
    def install_runtime(self, release_dir, progress): raise Unsupported("install_runtime")
    def register_background(self, units): raise Unsupported("register_background")
    def store_secret(self, name, value): raise Unsupported("store_secret")
    def health(self) -> dict: raise Unsupported("health")
    def launch_app(self): raise Unsupported("launch_app")
    def uninstall(self, keep_data=True): raise Unsupported("uninstall")
    def capabilities(self) -> dict:
        """Modules that need stronger isolation stay disabled where it is missing (SL103 safety correction)."""
        full = self.isolation == "linux-full"
        return {"observation": True, "dashboards": True, "foundry_ingestion": full, "research_scouts": full, "paper_execution": False, "live_execution": False}
