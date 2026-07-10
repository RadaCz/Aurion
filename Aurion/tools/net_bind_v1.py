"""Race-free local server binding under parallel test runs.

2026-07-10 forensics: full `pytest -n auto` sweeps flaked a different pair of
infrastructure-heavy tests each run. Root cause: on Windows, SO_REUSEADDR
(unconditionally enabling allow_reuse_address) lets a SECOND socket bind a
port another server is actively LISTENING on — both binds succeed and the
two servers silently split incoming connections. Concurrent xdist workers
were occasionally serving each other's requests from foreign workdirs.

On POSIX, SO_REUSEADDR only relaxes TIME_WAIT reuse (the intended meaning),
so it stays enabled there. On Windows every local test/gate server binds
with SO_EXCLUSIVEADDRUSE instead, which makes any second bind fail loudly.

Usage in an HTTPServer subclass:

    class _Server(HTTPServer):
        allow_reuse_address = REUSE_ADDRESS
        def server_bind(self):
            bind_socket_exclusively(self.socket)
            HTTPServer.server_bind(self)
"""

from __future__ import annotations

import os
import socket

REUSE_ADDRESS = (os.name != "nt")


def bind_socket_exclusively(sock: socket.socket) -> None:
    """On Windows, claim the port exclusively (no silent theft)."""
    if os.name == "nt":
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
