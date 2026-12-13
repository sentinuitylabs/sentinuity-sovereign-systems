"""macOS adapter: NOT IMPLEMENTED in this build. Planned: native Apple-silicon bundle, LaunchAgent via SMAppService, Keychain.
macOS has no seccomp/namespaces: isolation is process-level only, so stronger-isolation modules stay disabled."""
from .base import Adapter, Unsupported


class MacAdapter(Adapter):
    name = "macos"; isolation = "process"
    def check_prereqs(self): raise Unsupported("macOS installer not implemented or tested yet")
