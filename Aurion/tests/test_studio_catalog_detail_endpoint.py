from __future__ import annotations

import http.client
import json
import os
import tempfile
import threading
import time
from http.server import HTTPServer

import studio.http_api as studio_http_api
from studio.http_api import Handler


def _start_studio_server(*, workdir: str) -> tuple[HTTPServer, int, threading.Thread]:
    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    httpd.workdir = workdir
    here = os.path.dirname(studio_http_api.__file__)
    httpd.ui_root = os.path.join(here, "ui")

    port = int(httpd.server_address[1])
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    deadline = time.monotonic() + 2.0
    last_err: str | None = None
    while time.monotonic() < deadline:
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
            conn.request("GET", "/health")
            resp = conn.getresponse()
            resp.read()
            if resp.status == 200:
                return httpd, port, thread
        except (OSError, TimeoutError, ConnectionError, http.client.RemoteDisconnected) as e:
            last_err = repr(e)

    raise AssertionError(f"Studio server not ready; last_err={last_err}")


def test_studio_catalog_detail_endpoint_returns_template_and_meta() -> None:
    with tempfile.TemporaryDirectory() as d:
        httpd, port, _t = _start_studio_server(workdir=d)
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            conn.request("GET", "/catalog/static_docs")
            resp = conn.getresponse()
            raw = resp.read()
            assert resp.status == 200, f"Expected 200, got {resp.status}, body={raw[:200]!r}"
            obj = json.loads(raw.decode("utf-8"))
            assert obj.get("status") == "ok"
            tpl = obj.get("template")
            assert isinstance(tpl, dict)
            assert tpl.get("template_id") == "static_docs"
            meta = obj.get("meta")
            assert isinstance(meta, dict)
            assert isinstance(meta.get("featured_template_id"), str)
            assert isinstance(meta.get("generator_status"), str)
            assert isinstance(meta.get("generator_meta"), dict)
        finally:
            httpd.shutdown()
            httpd.server_close()
