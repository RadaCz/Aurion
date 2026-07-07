"""Web CORS origin computation for shared/public play sessions.

The Game API write guard (`_reject_bad_origin_for_write`) allows an Origin only
when it is in the allowlist. The default allowlist is localhost-only, so a LAN or
tunnel (ngrok/cloudflared) tester — whose browser sends the PUBLIC origin — is
rejected with 403 `bad_origin` unless `AURION_WEB_CORS_ORIGINS` is configured.

This module is the single, testable place that derives the allowlist for a
shared session from the public base URL and the serve port. It never opens a
wildcard: an unknown origin is still rejected.
"""

from __future__ import annotations

from typing import Iterable, List, Optional
from urllib.parse import urlsplit

# Localhost UI ports the guard trusts by default (kept in sync with
# clients.game_api.service._cors_allowed_origin).
_LOCAL_DEFAULT_PORTS = (8088, 8080, 7070, 7777, 8098)


def normalize_origin(value: Optional[str]) -> str:
    """Return a bare Origin (scheme://host[:port]) or '' if not derivable.

    Strips any path/query/fragment and a trailing slash. A browser Origin header
    never carries a path, so the allowlist must store the bare origin.
    """
    raw = str(value or "").strip()
    if not raw:
        return ""
    # Bare host:port without scheme -> assume http so urlsplit parses a netloc.
    if "://" not in raw:
        raw = "http://" + raw
    parts = urlsplit(raw)
    if not parts.scheme or not parts.netloc:
        return ""
    return f"{parts.scheme}://{parts.netloc}"


def compute_web_cors_origins(
    *,
    base: Optional[str] = None,
    serve_port: Optional[int] = None,
    extra: Optional[Iterable[str]] = None,
) -> List[str]:
    """Compute the allowlist for a shared session.

    - Localhost defaults (so the operator's own machine keeps working).
    - The serve port on localhost (canonical AURION.cmd play / preview).
    - The public base origin (LAN IP URL or tunnel URL) that testers actually hit.
    - Any explicit extra origins.

    Returns a sorted, de-duplicated list of bare origins. Never contains '*'.
    """
    out = set()
    for port in _LOCAL_DEFAULT_PORTS:
        out.add(f"http://127.0.0.1:{port}")
        out.add(f"http://localhost:{port}")
    if serve_port:
        out.add(f"http://127.0.0.1:{int(serve_port)}")
        out.add(f"http://localhost:{int(serve_port)}")
    base_origin = normalize_origin(base)
    if base_origin:
        out.add(base_origin)
    for e in extra or ():
        o = normalize_origin(e)
        if o:
            out.add(o)
    out.discard("*")
    return sorted(out)
