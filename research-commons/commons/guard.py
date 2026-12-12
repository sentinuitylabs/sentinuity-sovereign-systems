"""Network guard: while active, any attempt to open a network connection raises NetworkBlocked.

The replay engine runs entirely inside this guard, so a rule set evaluation cannot reach a price
feed, an exchange, a wallet service or anything else on the network, even by accident.
"""
from __future__ import annotations

import contextlib
import socket


class NetworkBlocked(RuntimeError):
    """Raised when code tries to use the network inside the research sandbox."""


def _blocked(*_a, **_k):
    raise NetworkBlocked("network access is disabled inside the Research Commons replay")


class _BlockedSocket(socket.socket):
    def connect(self, *a, **k): _blocked()
    def connect_ex(self, *a, **k): _blocked()
    def sendto(self, *a, **k): _blocked()


@contextlib.contextmanager
def no_network():
    saved = (socket.socket, socket.create_connection, socket.getaddrinfo, socket.gethostbyname)
    socket.socket = _BlockedSocket
    socket.create_connection = _blocked
    socket.getaddrinfo = _blocked
    socket.gethostbyname = _blocked
    try:
        yield
    finally:
        socket.socket, socket.create_connection, socket.getaddrinfo, socket.gethostbyname = saved
