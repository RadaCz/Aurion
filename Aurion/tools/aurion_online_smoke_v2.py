"""Aurion Online Smoke v2 — single public domain (Online Operating Baseline, BLOK E).

v1 proved Game and Studio on their *own* ports. v2 proves the real online truth:
ONE base URL, every surface reached through the reverse proxy exactly as a human
browser would. Point it at a live domain or a local reverse-proxy dry run:

    python -m tools.aurion_online_smoke_v2 --base https://aurion.io
    python -m tools.aurion_online_smoke_v2 --base http://127.0.0.1:8088   # local proxy

Route map (public path -> backend after the proxy strips /game, /studio):
    GET  /                         Portal
    GET  /play.html                CANONICAL player client (aurion_web/play.html, single-origin)
    GET  /game                     legacy Game UI     (-> Game /; not the player path anymore)
    GET  /api/health               Game health        (-> Game /api/health, prefix kept)
    POST /api/game/beta/start      player start
    GET  /api/game/profile         profile
    GET  /api/game/export          export proof
    GET  /studio                   Studio UI          (-> Studio /)
    GET  /studio/health            Studio health      (-> Studio /health)
    GET  /studio/catalog           catalog            (-> Studio /catalog)
    POST /studio/studio/order/create  demo order      (-> Studio /studio/order/create)
    GET  /status                   status page
    GET  /proofs                   proof hub
    GET  /api/ops/outbox_since     blocked w/o key, allowed with key

Verdict: AURION_ONLINE_TRUTH_PASS / AURION_ONLINE_TRUTH_FAIL.
"""

from __future__ import annotations

import http.client
import ssl
import sys
from functools import partial
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

STUDIO_PREFIX = "/studio"


def game_path(internal: str) -> str:
    """Public path for a Game endpoint (Game keeps /api; UI lives at /game/).

    The trailing slash matters: a browser at /game/ resolves the UI's relative
    asset paths (src="ui/...") under /game/, which the proxy strips back to the
    Game root. /game (no slash) would resolve assets at site root and 404.
    """
    if internal == "/":
        return "/game/"
    return internal  # /api/... is kept by the proxy


def studio_path(internal: str) -> str:
    """Public path for a Studio endpoint: the /studio prefix is stripped by the proxy."""
    if internal == "/":
        return STUDIO_PREFIX + "/"
    return STUDIO_PREFIX + internal


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _looks_html(body: Any) -> bool:
    """True if the body is an actual HTML UI page (not an API JSON root)."""
    if not isinstance(body, str):
        return False
    low = body.lower()
    return "<html" in low or "<!doctype" in low or "<script" in low


def _http(base: str, method: str, path: str, *, body: Optional[dict] = None,
          headers: Optional[dict] = None, timeout: int = 10, insecure: bool = False) -> tuple[int, Any]:
    u = urlparse(base)
    host = u.hostname or "127.0.0.1"
    port = u.port or (443 if u.scheme == "https" else 80)
    if u.scheme == "https":
        ctx = None
        if insecure:  # self-signed local TLS dry run; real public certs verify normally
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        conn: http.client.HTTPConnection = http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
    else:
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
    data = None
    hdrs = dict(headers or {})
    hdrs.setdefault("Accept", "application/json")
    hdrs.setdefault("ngrok-skip-browser-warning", "true")  # harmless off-tunnel; bypasses ngrok free interstitial
    if body is not None:
        data = canonical_dumps(body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    base_path = u.path.rstrip("/") if u.path and u.path != "/" else ""
    full = base_path + path
    try:
        conn.request(method.upper(), full, body=data, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        try:
            import json as _json
            obj = _json.loads(raw.decode("utf-8")) if raw else {}
        except (ValueError, UnicodeDecodeError):
            obj = raw.decode("utf-8", "replace")
        return int(resp.status), obj
    except (OSError, http.client.HTTPException) as e:
        return 0, {"error": str(e)}
    finally:
        conn.close()


def run_smoke(*, base: str, ops_key: Optional[str] = None,
              report_path: Path, insecure: bool = False) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    _call = partial(_http, base, insecure=insecure)

    def reachable(st: int) -> bool:
        # Static/redirect surfaces: any non-error, non-missing response proves routing.
        return st in (200, 301, 302, 304, 308)

    # --- Portal + static surfaces ---
    st, _ = _call("GET", "/")
    checks.append(_chk("portal_root", reachable(st), f"st={st}"))
    st, _ = _call("GET", "/status")
    checks.append(_chk("status_page", reachable(st), f"st={st}"))
    st, _ = _call("GET", "/proofs")
    checks.append(_chk("proofs_page", reachable(st), f"st={st}"))

    # --- Game through the proxy ---
    # Legacy text dashboard at /game/ (kept for back-compat; NOT the player path anymore).
    st, body = _call("GET", game_path("/"))
    checks.append(_chk("legacy_game_ui", st == 200 and _looks_html(body),
                       f"st={st} html={_looks_html(body)}"))
    # CANONICAL player client: aurion_web/play.html served single-origin (the real player path).
    st_p, body_p = _call("GET", "/play.html")
    _play_markers = _looks_html(body_p) and ('data-tab="village"' in (body_p or "")) and ('id="view"' in (body_p or ""))
    checks.append(_chk("canonical_player_ui", st_p == 200 and _play_markers,
                       f"st={st_p} markers={_play_markers}"))
    st, _ = _call("GET", "/api/health")
    checks.append(_chk("game_health", st == 200, f"st={st}"))

    st, beta = _call("POST", "/api/game/beta/start",
                     body={"client": "smoke_v2", "scan_radius": 2, "version": "smoke_v2",
                           "player_id": "smoke_v2_player"})
    player_id = str((beta or {}).get("player_id") or "") if isinstance(beta, dict) else ""
    checks.append(_chk("game_beta_start", st == 200 and bool(player_id), f"st={st} player={player_id}"))

    if player_id:
        st, _ = _call("GET", f"/api/game/profile?player_id={player_id}")
        checks.append(_chk("game_profile", st == 200, f"st={st}"))
    else:
        checks.append(_chk("game_profile", False, "no player_id"))

    st, exp = _call("GET", "/api/game/export?stage=MVP_READY")
    checks.append(_chk("game_export_proof", st == 200 and isinstance(exp, dict)
                       and bool(exp.get("schema")), f"st={st}"))

    # --- Studio through the proxy ---
    st, body = _call("GET", studio_path("/"))
    checks.append(_chk("studio_ui", st == 200 and _looks_html(body),
                       f"st={st} html={_looks_html(body)}"))
    st, _ = _call("GET", studio_path("/health"))
    checks.append(_chk("studio_health", st == 200, f"st={st}"))

    st, catalog = _call("GET", studio_path("/catalog"))
    templates = (catalog or {}).get("templates") if isinstance(catalog, dict) else None
    featured = str((catalog or {}).get("featured_template_id") or "") if isinstance(catalog, dict) else ""
    checks.append(_chk("studio_catalog", st == 200 and bool(templates), f"st={st}"))

    if featured:
        st, order = _call("POST", studio_path("/studio/order/create"),
                          body={"template_id": featured, "options": {}})
        oid = str((order or {}).get("order_id") or "") if isinstance(order, dict) else ""
        checks.append(_chk("studio_demo_order", st == 200 and bool(oid), f"st={st} order={oid}"))
    else:
        checks.append(_chk("studio_demo_order", False, "no featured template"))

    # --- Ops auth through the public /api ---
    st_no, _ = _call("GET", "/api/ops/outbox_since?cursor=0&limit=3")
    checks.append(_chk("ops_blocked_without_key", st_no in (401, 403, 503), f"st={st_no}"))
    if ops_key:
        st_yes, _ = _call("GET", "/api/ops/outbox_since?cursor=0&limit=3",
                          headers={"X-Aurion-API-Key": ops_key})
        checks.append(_chk("ops_allowed_with_key", st_yes == 200, f"st={st_yes}"))
    else:
        checks.append(_chk("ops_allowed_with_key", True, "skipped (no ops_key provided)"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "aurion_online_smoke_v2",
        "ok": len(failed) == 0,
        "verdict": "AURION_ONLINE_TRUTH_PASS" if not failed else "AURION_ONLINE_TRUTH_FAIL",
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
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://127.0.0.1:8088",
                   help="single public base URL, e.g. https://aurion.io")
    p.add_argument("--ops-key", default=None)
    p.add_argument("--insecure", action="store_true",
                   help="skip TLS verification (self-signed local HTTPS dry run only)")
    p.add_argument("--report", default=str(ROOT / "reports" / "aurion_online_smoke_v2.json"))
    a = p.parse_args()
    out = run_smoke(base=a.base, ops_key=a.ops_key, insecure=a.insecure,
                    report_path=guard_repo_write(Path(a.report).resolve()))
    sys.exit(0 if out["ok"] else 1)
