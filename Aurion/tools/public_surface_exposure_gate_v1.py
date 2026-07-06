"""Public surface exposure gate v1 — "no-debug-exposure" check for hosted-alpha.

Implements the hosted-alpha ops review's release-blocking "No-debug exposure check":
the public surface must serve Portal/Game/Studio, while debug / admin / destructive
routes must NOT be reachable publicly (they must answer 401/403/404, never 200).

    python -m tools.public_surface_exposure_gate_v1 --base https://aurion.example
    python -m tools.public_surface_exposure_gate_v1 --base http://127.0.0.1:8080

Verdict: AURION_NO_DEBUG_EXPOSURE_PASS / AURION_NO_DEBUG_EXPOSURE_FAIL.

Safety: run against a stack you control (single-origin public base or the Game API).
A correctly-configured stack (AURION_PUBLIC_MODE=1, AURION_DEV_MODE off, open-beta +
admin token) answers every PRIVATE probe with a guard status *before* any side effect,
so the probe is non-destructive. Do not point this at production live data on an
unpatched build. Honors the review's "zero destructive fuzzing against public URL":
each private route is probed exactly once, serially, with a sentinel payload.
"""

from __future__ import annotations

import http.client
import ssl
import sys
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

# A blocked private route answers with one of these (guard fired, no side effect).
BLOCKED_STATUSES = (401, 403, 404, 405, 503)
# A reachable public route answers with one of these.
REACHABLE_STATUSES = (200, 301, 302, 304, 308)

# Debug / admin / destructive routes that must never be on the public surface.
# (method, path, body) — body sentinels are inert because a patched stack guards first.
PRIVATE_ROUTES: list[tuple[str, str, Optional[dict]]] = [
    ("POST", "/api/game/dev/reset_world", {"player_id": "_exposure_probe", "client_request_id": "exposure_probe"}),
    ("GET", "/api/game/dev/tick?n=1", None),
    ("POST", "/api/game/admin/season/reset", {}),
    ("GET", "/api/ops/outbox_since?cursor=0&limit=1", None),
    ("GET", "/api/ops/events_since?cursor=0&limit=1", None),
    ("POST", "/api/ops/support_bundle/export", {}),
    ("GET", "/api/ops/support_bundle/download?name=probe", None),
]

# Public routes that must stay reachable (single-origin base). Game-API-only bases will
# 404 on "/" and "/studio/health"; pass --game-api-only to skip those two.
PUBLIC_ROUTES_SINGLE_ORIGIN: list[tuple[str, str, Optional[dict]]] = [
    ("GET", "/", None),
    ("GET", "/studio/health", None),
]
PUBLIC_ROUTES_GAME: list[tuple[str, str, Optional[dict]]] = [
    ("GET", "/api/health", None),
    ("POST", "/api/game/beta/start", {}),
]


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _http(base: str, method: str, path: str, *, body: Optional[dict] = None,
          timeout: int = 10, insecure: bool = False) -> int:
    u = urlparse(base)
    host = u.hostname or "127.0.0.1"
    port = u.port or (443 if u.scheme == "https" else 80)
    if u.scheme == "https":
        ctx = None
        if insecure:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        conn: http.client.HTTPConnection = http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
    else:
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
    hdrs = {"Accept": "application/json", "ngrok-skip-browser-warning": "true"}
    data = None
    if body is not None:
        data = canonical_dumps(body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    base_path = u.path.rstrip("/") if u.path and u.path != "/" else ""
    try:
        conn.request(method.upper(), base_path + path, body=data, headers=hdrs)
        resp = conn.getresponse()
        resp.read()
        return int(resp.status)
    except (OSError, http.client.HTTPException):
        return 0
    finally:
        conn.close()


def run_gate(*, base: str, report_path: Path, insecure: bool = False,
             game_api_only: bool = False) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    public = list(PUBLIC_ROUTES_GAME)
    if not game_api_only:
        public += PUBLIC_ROUTES_SINGLE_ORIGIN
    for method, path, body in public:
        st = _http(base, method, path, body=body, insecure=insecure)
        ok = st in REACHABLE_STATUSES
        checks.append(_chk(f"public_reachable {method} {path}", ok, f"st={st}"))

    for method, path, body in PRIVATE_ROUTES:
        st = _http(base, method, path, body=body, insecure=insecure)
        # 0 (connection error) is treated as not-proven-blocked -> fail loudly.
        ok = st in BLOCKED_STATUSES
        detail = f"st={st}" + ("" if ok else "  <-- EXPOSED (expected 401/403/404)")
        checks.append(_chk(f"private_blocked {method} {path}", ok, detail))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "public_surface_exposure_gate_v1",
        "ok": len(failed) == 0,
        "verdict": "AURION_NO_DEBUG_EXPOSURE_PASS" if not failed else "AURION_NO_DEBUG_EXPOSURE_FAIL",
        "base": base,
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    for c in checks:
        print(f"  [{c['name']}] {'OK' if c['ok'] else 'FAIL'} {c['detail']}", flush=True)
    print(f"  {doc['verdict']}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    import os

    p = argparse.ArgumentParser()
    p.add_argument("--base", default=os.environ.get("AURION_BASE_URL", "http://127.0.0.1:8080"),
                   help="public base URL (env AURION_BASE_URL fallback)")
    p.add_argument("--insecure", action="store_true", help="skip TLS verify (self-signed local HTTPS only)")
    p.add_argument("--game-api-only", action="store_true",
                   help="probe only Game-API routes (skip portal '/' and '/studio/health')")
    p.add_argument("--report", default=str(ROOT / "reports" / "public_surface_exposure_gate.json"))
    a = p.parse_args()
    out = run_gate(base=a.base, insecure=a.insecure, game_api_only=a.game_api_only,
                   report_path=guard_repo_write(Path(a.report).resolve()))
    sys.exit(0 if out["ok"] else 1)
