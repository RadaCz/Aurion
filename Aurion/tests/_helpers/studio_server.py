"""Shared helper for starting the Studio HTTP server in tests.

Race-free port allocation: the server binds port 0 itself (exclusively on
Windows — see studio.http_api._StudioHTTPServer) and reports the real port.
The old bind->close->rebind probe (_free_port) was a TOCTOU window in which
any concurrent xdist worker could claim or, with SO_REUSEADDR on Windows,
silently steal the port.

This is test-only code.
"""

from __future__ import annotations

import threading
from typing import Tuple


def start_studio_server_thread(workdir, host: str = "127.0.0.1") -> Tuple[object, int]:
    """Bind port 0 and serve in a daemon thread. Returns (httpd, port).

    The listening socket is bound and listening before this returns, so
    clients may connect immediately; existing /health waits in tests keep
    working unchanged.
    """
    from studio.http_api import create_server

    httpd, port = create_server(str(workdir), host=host, port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port
