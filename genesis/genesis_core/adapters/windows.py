"""Windows adapter: NOT IMPLEMENTED in this build. Planned design (SL103 docs/GENESIS_ARCHITECTURE.md):
native Genesis window; dedicated WSL2 distribution 'Sentinuity' imported from a signed rootfs; a per-user logon task runs a
small supervisor that holds one wsl.exe process open (systemd alone does not keep a distro alive); global .wslconfig and other
distributions are never changed; secrets in Windows Credential Manager; RunOnce resume after the Virtual Machine Platform reboot."""
from .base import Adapter, Unsupported


class WindowsAdapter(Adapter):
    name = "windows"; isolation = "linux-full"   # inside WSL2, once implemented
    def check_prereqs(self): raise Unsupported("Windows installer not implemented or tested yet")
