"""Kernel-enforced network denial for the ingestion worker, without user namespaces or AppArmor changes.

Installs a seccomp-BPF filter (unprivileged: requires only PR_SET_NO_NEW_PRIVS) that:
  * kills the process on any non-x86_64 syscall ABI,
  * returns EACCES for socket()/socketpair() with any family other than AF_UNIX (blocks IPv4, IPv6, netlink, packet...),
  * returns EACCES for io_uring_setup/enter/register (no io_uring socket bypass) and for every x32-ABI syscall.
Once installed it cannot be removed by the process or its children. Apply before importing parser libraries.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import platform
import struct

PR_SET_NO_NEW_PRIVS, PR_SET_SECCOMP, SECCOMP_MODE_FILTER = 38, 22, 2
RET_ALLOW, RET_KILL = 0x7FFF0000, 0x80000000
RET_EACCES = 0x00050000 | 13
AUDIT_ARCH_X86_64 = 0xC000003E
LD_W_ABS, JEQ_K, JGE_K, RET_K = 0x20, 0x15, 0x35, 0x06
NR_SOCKET, NR_SOCKETPAIR, NR_IOURING = 41, 53, (425, 426, 427)
AF_UNIX = 1


class SandboxError(RuntimeError):
    pass


def _program():
    ins, labels, fix = [], {}, []
    def emit(code, k=0, jt=None, jf=None): ins.append([code, jt, jf, k]); fix.append(len(ins) - 1)
    def label(n): labels[n] = len(ins)
    emit(LD_W_ABS, 4)                                   # arch
    emit(JEQ_K, AUDIT_ARCH_X86_64, "nr", "kill")
    label("kill"); emit(RET_K, RET_KILL)
    label("nr"); emit(LD_W_ABS, 0)                      # syscall number
    emit(JGE_K, 0x40000000, "deny", "c1")
    label("c1"); emit(JEQ_K, NR_IOURING[0], "deny", "c2")
    label("c2"); emit(JEQ_K, NR_IOURING[1], "deny", "c3")
    label("c3"); emit(JEQ_K, NR_IOURING[2], "deny", "c4")
    label("c4"); emit(JEQ_K, NR_SOCKET, "fam", "c5")
    label("c5"); emit(JEQ_K, NR_SOCKETPAIR, "fam", "allow")
    label("fam"); emit(LD_W_ABS, 16)                    # args[0] low 32 bits = address family
    emit(JEQ_K, AF_UNIX, "allow", "deny")
    label("deny"); emit(RET_K, RET_EACCES)
    label("allow"); emit(RET_K, RET_ALLOW)
    out = []
    for pc, (code, jt, jf, k) in enumerate(ins):
        jtv = 0 if jt is None else labels[jt] - (pc + 1)
        jfv = 0 if jf is None else labels[jf] - (pc + 1)
        if not (0 <= jtv < 256 and 0 <= jfv < 256): raise SandboxError("bad jump")
        out.append(struct.pack("HBBI", code, jtv, jfv, k))
    return b"".join(out), len(ins)


def deny_network() -> str:
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise SandboxError(f"seccomp network filter supports Linux x86_64 only (this is {platform.system()} {platform.machine()})")
    libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
    prog, n = _program()
    buf = ctypes.create_string_buffer(prog, len(prog))

    class SockFprog(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
    fp = SockFprog(n, ctypes.cast(buf, ctypes.c_void_p))
    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        raise SandboxError(f"PR_SET_NO_NEW_PRIVS failed errno={ctypes.get_errno()}")
    if libc.prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ctypes.byref(fp), 0, 0) != 0:
        raise SandboxError(f"seccomp filter refused errno={ctypes.get_errno()}")
    return "seccomp"
