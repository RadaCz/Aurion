"""Regression: the single-domain proxy survives a browser-style burst.

Opening the game UI fires ~33 JS module requests in parallel. The backend's
listen backlog can reset a few; without the proxy's retry + deep backlog those
surfaced as 502 and the UI stuck on "Loading...". This fires the same parallel
burst and asserts NO request fails.
"""

from __future__ import annotations

import http.client
import os
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import HTTPServer
from pathlib import Path

import pytest
from tools.net_bind_v1 import REUSE_ADDRESS, bind_socket_exclusively

pytestmark = [pytest.mark.gate, pytest.mark.e2e, pytest.mark.slow_io]


class _Reuse(HTTPServer):
    allow_reuse_address = REUSE_ADDRESS

    def server_bind(self):
        bind_socket_exclusively(self.socket)
        HTTPServer.server_bind(self)


def test_proxy_survives_parallel_asset_burst() -> None:
    from game.mvp.tick_runner import init_workdir
    from tests._helpers.game_api_server import start_game_api_server
    from tools.local_reverse_proxy_v1 import ProxyHTTPServer, _make_handler
    import studio.http_api as smod

    repo = Path(__file__).resolve().parents[1]
    webui = repo / "clients" / "game_api" / "web_ui"
    assets = sorted("/game/" + p.relative_to(webui).as_posix()
                    for p in webui.rglob("*.js"))
    assert len(assets) >= 10, "expected many UI module assets"

    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        gwd, swd = tdp / "g", tdp / "s"
        gwd.mkdir()
        swd.mkdir()
        init_workdir(str(gwd), seed=1, season_length_ticks=1000)

        studio = _Reuse(("127.0.0.1", 0), smod.Handler)
        studio.workdir = str(swd)  # type: ignore[attr-defined]
        studio.ui_root = os.path.join(os.path.dirname(smod.__file__), "ui")  # type: ignore[attr-defined]
        sp = int(studio.server_address[1])
        threading.Thread(target=studio.serve_forever, daemon=True).start()
        try:
            with start_game_api_server(workdir=str(gwd), web_root=str(webui)) as (gsrv, gp):
                try:
                    gsrv.socket.listen(256)
                except OSError:
                    pass
                proxy = ProxyHTTPServer(("127.0.0.1", 0),
                                        _make_handler(("127.0.0.1", gp), ("127.0.0.1", sp), repo / "aurion_web"))
                pp = int(proxy.server_address[1])
                threading.Thread(target=proxy.serve_forever, daemon=True).start()
                # Probe the proxy ready WITHOUT a wall-clock sleep (test hygiene rule).
                for _ in range(200):
                    try:
                        wc = http.client.HTTPConnection("127.0.0.1", pp, timeout=5)
                        wc.request("GET", "/api/health")
                        wr = wc.getresponse()
                        wr.read()
                        wc.close()
                        if wr.status == 200:
                            break
                    except OSError:
                        continue

                def fetch(path: str) -> int:
                    c = http.client.HTTPConnection("127.0.0.1", pp, timeout=20)
                    try:
                        c.request("GET", path)
                        r = c.getresponse()
                        r.read()
                        return int(r.status)
                    finally:
                        c.close()

                try:
                    with ThreadPoolExecutor(max_workers=40) as ex:
                        results = list(ex.map(fetch, assets * 2))
                finally:
                    proxy.shutdown()
                    proxy.server_close()
        finally:
            studio.shutdown()
            studio.server_close()

    bad = [s for s in results if s != 200]
    assert not bad, f"{len(bad)}/{len(results)} asset requests failed (e.g. {bad[:5]})"
