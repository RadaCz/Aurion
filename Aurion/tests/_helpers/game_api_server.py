"""Shared helper for starting the Game API server in tests.

Goals:
- Reduce duplication in HTTP tests that boot the same server.
- Ensure clean shutdown on Windows: shutdown + server_close + thread join.
- Avoid time.sleep usage in tests.

This is test-only code.
"""

from __future__ import annotations

import http.client
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Optional, Tuple, Union

from clients.game_api.service import _ServerConfig, create_server


def _default_web_root() -> Path:
    """Return the canonical player UI root (aurion_web/play.html).

    Playwright and HTTP smoke tests load the modular play client. Legacy
    clients/game_api/web_ui is maintenance-only and requires --run-legacy.
    """

    # tests/_helpers/game_api_server.py -> tests/_helpers -> tests -> repo_root
    repo_root = Path(__file__).resolve().parents[2]
    return (repo_root / "aurion_web").resolve()


def _probe_ready(host: str, port: int) -> None:
    """Block until /api/health responds or fail fast.

    Implementation intentionally avoids time-based sleeps.
    """

    last_err: Optional[BaseException] = None
    for _ in range(80):
        try:
            conn = http.client.HTTPConnection(host, port, timeout=1)
            try:
                conn.request("GET", "/api/health")
                resp = conn.getresponse()
                _ = resp.read()
                if resp.status == 200:
                    return
            finally:
                conn.close()
        except (OSError, http.client.HTTPException) as e:
            last_err = e
            continue

    raise AssertionError(f"Game API server did not become ready on {host}:{port}; last_err={last_err!r}")


@contextmanager
def start_game_api_server(*, workdir: str, web_root: Optional[str] = None, host: str = "127.0.0.1") -> Iterator[Tuple[object, int]]:
    """Start the Game API server for tests.

    Yields (httpd, port).
    """
    import os
    os.environ.setdefault("AURION_DISABLE_RATE_LIMIT", "1")

    root = Path(web_root).resolve() if web_root else None
    cfg = _ServerConfig(workdir=workdir, web_root=root)
    httpd, port = create_server(cfg, host=host, port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    _probe_ready(host, port)

    try:
        yield httpd, port
    finally:
        httpd.shutdown()
        httpd.server_close()
        t.join(timeout=2.0)


@dataclass(frozen=True)
class _RunningGameApiServer:
    """Thin wrapper returned by run_game_api_server.

    The UI smoke test expects an object with a stable base_url.
    """

    base_url: str
    host: str
    port: int
    httpd: Any


@contextmanager
def run_game_api_server(
    *,
    work_root: Union[str, Path],
    web_root: Optional[Union[str, Path]] = None,
    host: str = "127.0.0.1",
) -> Iterator[_RunningGameApiServer]:
    """Backward-compatible helper expected by UI tests.

    Yields an object with .base_url.
    """

    workdir = str(Path(work_root).resolve())
    if web_root is None:
        web_root_s = str(_default_web_root())
    else:
        web_root_s = str(Path(web_root).resolve())

    with start_game_api_server(workdir=workdir, web_root=web_root_s, host=host) as (httpd, port):
        yield _RunningGameApiServer(base_url=f"http://{host}:{port}", host=host, port=port, httpd=httpd)
