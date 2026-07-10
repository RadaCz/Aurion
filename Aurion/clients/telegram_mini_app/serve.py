from __future__ import annotations

import argparse
import os as _os
import http.server
import socketserver
from pathlib import Path
from typing import Optional


def _is_within(child: Path, root: Path) -> bool:
    """Return True if *child* is inside *root* (after resolve)."""
    try:
        child.relative_to(root)
        return True
    except ValueError:
        return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8088)
    ap.add_argument("--host", type=str, default="127.0.0.1")
    ap.add_argument(
        "--ready-file",
        type=str,
        default="",
        help="If set, write this file after the server successfully binds.",
    )
    args = ap.parse_args()

    static_root = Path(__file__).resolve().parent / "static"
    repo_root = static_root.parents[2]
    assets_generated = repo_root / "assets" / "generated"

    static_root_resolved = static_root.resolve()
    assets_generated_resolved = assets_generated.resolve()

    class Handler(http.server.SimpleHTTPRequestHandler):
        """Static server for the Web UI (also used by Telegram Mini App)."""

        # Serve /assets/generated/... read-only from repo root, and everything else from miniapp static.
        def translate_path(self, path: str) -> str:
            p = path.split("?", 1)[0].split("#", 1)[0]
            if p.startswith("/assets/generated/"):
                rel = p[len("/assets/generated/"):].lstrip("/")
                target = (assets_generated / rel).resolve()
                if not _is_within(target, assets_generated_resolved):
                    return str((static_root / "index.html").resolve())
                return str(target)

            target = (static_root / p.lstrip("/")).resolve()
            if not _is_within(target, static_root_resolved):
                return str((static_root / "index.html").resolve())
            return str(target)

    ready_path: Optional[Path] = None
    if args.ready_file:
        try:
            ready_path = Path(args.ready_file)
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            print("[OPS_WARN] invalid --ready-path", str(e))
            ready_path = None

    class _ThreadingTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
        """Threaded dev HTTP server with safe restart behavior."""

        # Windows SO_REUSEADDR allows silent port theft by a second listener;
        # bind exclusively there (POSIX keeps SO_REUSEADDR for fast restarts).
        allow_reuse_address = (_os.name != "nt")
        daemon_threads = True

        def server_bind(self):
            if _os.name == "nt":
                import socket as _socket
                self.socket.setsockopt(_socket.SOL_SOCKET, _socket.SO_EXCLUSIVEADDRUSE, 1)
            socketserver.TCPServer.server_bind(self)

    with _ThreadingTCPServer((args.host, args.port), Handler) as httpd:
        url = f"http://{args.host}:{args.port}/"
        print(f"Serving web UI on {url}")
        if ready_path is not None:
            try:
                ready_path.parent.mkdir(parents=True, exist_ok=True)
                ready_path.write_text(url, encoding="utf-8")
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                # Never break the server due to a ready-file failure.
                print("[OPS_WARN] ready-file write failed", str(e))
        httpd.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
