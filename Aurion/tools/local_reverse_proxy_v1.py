"""Local single-domain reverse proxy (Online Operating Baseline, BLOK F).

A tiny stand-in for Caddy so the single-domain model can be dry-run locally,
without a VPS. It applies the SAME routing contract as deploy/linux/Caddyfile:

    /api/*            -> Game   (prefix KEPT)
    /game, /game/*    -> Game   (prefix STRIPPED)
    /studio, /studio/*-> Studio (prefix STRIPPED)
    everything else   -> portal: real aurion_web static (--web-root, default) so
                         /, /status, /proofs serve real pages; /proofs redirects
                         to /status/proofs.html like Caddy. Pass --web-root '' for
                         a 200 stub (route-only dry run).

Usage (after starting Game on 8098 and Studio on 8080 locally):

    python -m tools.local_reverse_proxy_v1 --port 8088 --game 127.0.0.1:8098 --studio 127.0.0.1:8080
    python -m tools.aurion_online_smoke_v2 --base http://127.0.0.1:8088

The pure ``route()`` function mirrors the Caddy contract and is unit-tested.
"""

from __future__ import annotations

import argparse
import http.client
import mimetypes
import re
import ssl
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional, Tuple
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]

GAME = "game"
STUDIO = "studio"
PORTAL = "portal"

# R16 OPENER — per-proxy-boot cache-bust token. Mirror of the game_api
# service.py helper (R15 KROK 0a). The launcher wires this proxy as the
# actual :8080 static server for aurion_web/, so the same rewrite needs
# to apply here — otherwise `?v=v708` leaks to the owner's browser and
# stale JS runs across launcher restarts.
_CACHE_BUST_TOKEN = f"b{int(time.time() * 1000)}"
_CACHE_BUST_RE = re.compile(rb'\?v=[^"\'#& ]+')


def _rewrite_cache_bust(html_bytes: bytes) -> bytes:
    replacement = f"?v={_CACHE_BUST_TOKEN}".encode("utf-8")
    return _CACHE_BUST_RE.sub(replacement, html_bytes)


class ProxyHTTPServer(ThreadingHTTPServer):
    """Threaded proxy with a deep accept backlog so a browser's burst of ~40
    parallel asset requests (game UI modules) does not get connections reset."""
    daemon_threads = True
    request_queue_size = 256


def _strip_prefix(path: str, prefix: str) -> str:
    """Strip ``prefix`` from the path portion (Caddy handle_path semantics)."""
    query = ""
    if "?" in path:
        path, q = path.split("?", 1)
        query = "?" + q
    rest = path[len(prefix):]
    if not rest.startswith("/"):
        rest = "/" + rest  # "" -> "/", "xyz" -> "/xyz"
    return rest + query


def route(path: str) -> Tuple[str, str]:
    """Return (target, rewritten_path) for a public request path.

    target is one of GAME / STUDIO / PORTAL. Mirrors deploy/linux/Caddyfile.
    """
    p = path.split("?", 1)[0]
    if p == "/api" or p.startswith("/api/"):
        return (GAME, path)                       # keep /api prefix
    if p == "/game" or p.startswith("/game"):
        return (GAME, _strip_prefix(path, "/game"))
    if p == "/studio" or p.startswith("/studio"):
        return (STUDIO, _strip_prefix(path, "/studio"))
    return (PORTAL, path)


def _make_handler(game: Tuple[str, int], studio: Tuple[str, int],
                  web_root: Optional[Path] = None):
    upstreams = {GAME: game, STUDIO: studio}

    class _Proxy(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _portal(self, method: str) -> None:
            if web_root is None:
                body = b"Aurion portal (local dry-run proxy)\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if method != "HEAD":
                    self.wfile.write(body)
                return
            self._static(method)

        def _static(self, method: str) -> None:
            p = unquote(self.path.split("?", 1)[0])
            if p == "/proofs":  # mirror Caddy: redir /proofs -> /status/proofs.html
                self.send_response(302)
                self.send_header("Location", "/status/proofs.html")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            base = web_root.resolve()
            target = (base / p.lstrip("/")) if p.strip("/") else base
            try:
                target = target.resolve()
                target.relative_to(base)
            except (ValueError, OSError):
                self.send_error(403)
                return
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                self.send_error(404)
                return
            data = target.read_bytes()
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            # R16 OPENER (2026-07-16) — launcher walk caught that R15 KROK 0a
            # cache-bust rewrite was in game_api service.py but the launcher
            # (:8080) serves aurion_web/ statics via THIS proxy directly, not
            # through game_api. Owner playtest hit ?v=v708 despite the fix.
            # Fix: same rewrite here — regex-swap ?v=<x> to a per-boot token
            # on HTML responses. Boot token computed once per proxy process.
            if ctype.startswith("text/html"):
                data = _rewrite_cache_bust(data)
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            # R16 OPENER: also enforce no-store on all static responses
            # (game_api server already does this; parity here so both paths
            # send identical cache-directives).
            self.send_header("Cache-Control", "no-store")
            self.send_header("Pragma", "no-cache")
            self.end_headers()
            if method != "HEAD":
                self.wfile.write(data)

        def _handle(self, method: str) -> None:
            raw = self.path.split("?", 1)[0]
            if method in ("GET", "HEAD") and raw in ("/game", "/studio"):
                # Browser entry without a trailing slash: redirect so the UI's
                # relative asset paths resolve under the prefix (then get stripped).
                self.send_response(308)
                self.send_header("Location", raw + "/" + self.path[len(raw):])
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            target, new_path = route(self.path)
            if target == PORTAL:
                self._portal(method)
                return

            host, port = upstreams[target]
            length = int(self.headers.get("Content-Length") or 0)
            payload = self.rfile.read(length) if length else None
            fwd = {k: v for k, v in self.headers.items()
                   if k.lower() not in ("host", "connection", "x-forwarded-host", "x-forwarded-proto")}
            # Preserve the browser-visible authority for same-origin/CSRF checks.
            # http.client would otherwise synthesize Host from the internal
            # 127.0.0.1 upstream, making a legitimate ngrok POST look foreign.
            public_host = str(self.headers.get("Host") or "").strip()
            if public_host:
                fwd["Host"] = public_host
                fwd["X-Forwarded-Host"] = public_host
            forwarded_proto = str(self.headers.get("X-Forwarded-Proto") or "").strip().lower()
            fwd["X-Forwarded-Proto"] = forwarded_proto if forwarded_proto in ("http", "https") else "http"
            # A browser opening the game UI fires a burst of ~40 asset requests;
            # the backend's listen backlog can reset a few. Those must NOT surface
            # as 502 for a static .js — retry the transient resets a few times.
            last_err: Optional[BaseException] = None
            for _attempt in range(6):
                conn = http.client.HTTPConnection(host, port, timeout=20)
                try:
                    conn.request(method, new_path, body=payload, headers=fwd)
                    resp = conn.getresponse()
                    data = resp.read()
                    self.send_response(resp.status)
                    self.send_header("Content-Type",
                                     resp.getheader("Content-Type") or "application/octet-stream")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    if method != "HEAD":
                        self.wfile.write(data)
                    return
                except OSError as e:
                    last_err = e
                finally:
                    conn.close()
            msg = f"upstream {target} unreachable: {last_err}".encode("utf-8")
            self.send_response(502)
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)

        def do_GET(self) -> None:
            self._handle("GET")

        def do_POST(self) -> None:
            self._handle("POST")

        def do_HEAD(self) -> None:
            self._handle("HEAD")

        def log_message(self, *args) -> None:  # quiet
            return

    return _Proxy


def _hostport(s: str, default_port: int) -> Tuple[str, int]:
    if ":" in s:
        h, p = s.rsplit(":", 1)
        return (h or "127.0.0.1", int(p))
    return (s, default_port)


def wrap_tls(httpd: ThreadingHTTPServer, certfile: str, keyfile: str) -> None:
    """Wrap a (bound, listening) server socket in TLS. Self-signed certs are fine
    for a local HTTPS dry run — the smoke client uses an unverified context."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(certfile=certfile, keyfile=keyfile)
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)


def serve(*, port: int, game: Tuple[str, int], studio: Tuple[str, int],
          web_root: Optional[Path] = None,
          tls_cert: Optional[str] = None, tls_key: Optional[str] = None) -> None:
    handler = _make_handler(game, studio, web_root)
    httpd = ProxyHTTPServer(("127.0.0.1", port), handler)
    scheme = "http"
    if tls_cert and tls_key:
        wrap_tls(httpd, tls_cert, tls_key)
        scheme = "https"
    portal = f"static {web_root}" if web_root else "stub"
    print(f"local reverse proxy on {scheme}://127.0.0.1:{port}  "
          f"game={game[0]}:{game[1]} studio={studio[0]}:{studio[1]} portal={portal}", flush=True)
    print("routes: /api->game(keep)  /game->game(strip)  /studio->studio(strip)  /->portal", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8088)
    ap.add_argument("--game", default="127.0.0.1:8098")
    ap.add_argument("--studio", default="127.0.0.1:8080")
    ap.add_argument("--web-root", default=str(ROOT / "aurion_web"),
                    help="static portal root for / /status /proofs; pass '' for the stub")
    ap.add_argument("--tls-cert", default=None, help="PEM cert to serve HTTPS (with --tls-key)")
    ap.add_argument("--tls-key", default=None, help="PEM key to serve HTTPS (with --tls-cert)")
    a = ap.parse_args()
    wr = Path(a.web_root) if a.web_root else None
    serve(port=a.port, game=_hostport(a.game, 8098), studio=_hostport(a.studio, 8080),
          web_root=wr, tls_cert=a.tls_cert, tls_key=a.tls_key)
