"""Aurion Online Smoke v1 (Online Baseline).

Proves the *running* product over URLs, not internal Python calls. Point it at a
live deployment (or at locally-started services) and it walks the public flow:

  Game:   /api/health -> beta/start -> profile -> tile_explain -> export proof
  Studio: /health -> catalog -> demo order
  Ops:    blocked without key, allowed with the correct key (when ops_key given)

Verdict: AURION_ONLINE_SMOKE_PASS / AURION_ONLINE_SMOKE_FAIL.

Uses http.client (http + https). For a live domain, pass the proxied base URLs.
"""

from __future__ import annotations

import http.client
import json
import sys
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _http(base: str, method: str, path: str, *, body: Optional[dict] = None,
          headers: Optional[dict] = None, timeout: int = 10) -> tuple[int, Any]:
    u = urlparse(base)
    host = u.hostname or "127.0.0.1"
    port = u.port or (443 if u.scheme == "https" else 80)
    conn_cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    conn = conn_cls(host, port, timeout=timeout)
    data = None
    hdrs = dict(headers or {})
    hdrs.setdefault("Accept", "application/json")
    if body is not None:
        data = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    full = (u.path.rstrip("/") + path) if u.path and u.path != "/" else path
    try:
        conn.request(method.upper(), full, body=data, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        try:
            obj = json.loads(raw.decode("utf-8")) if raw else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            obj = raw.decode("utf-8", "replace")
        return int(resp.status), obj
    except (OSError, http.client.HTTPException) as e:
        return 0, {"error": str(e)}
    finally:
        conn.close()


def run_smoke(*, game_base: str, studio_base: str, ops_key: Optional[str] = None,
              report_path: Path) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    player_id = ""

    # --- Game ---
    st, health = _http(game_base, "GET", "/api/health")
    checks.append(_chk("game_health", st == 200, f"st={st}"))

    st, beta = _http(game_base, "POST", "/api/game/beta/start",
                     body={"client": "smoke", "scan_radius": 2, "version": "smoke", "player_id": "smoke_player"})
    player_id = str((beta or {}).get("player_id") or "") if isinstance(beta, dict) else ""
    checks.append(_chk("game_beta_start", st == 200 and bool(player_id), f"st={st} player={player_id}"))

    if player_id:
        st, _ = _http(game_base, "GET", f"/api/game/profile?player_id={player_id}")
        checks.append(_chk("game_profile", st == 200, f"st={st}"))
        st, _ = _http(game_base, "GET", f"/api/game/map/tile_explain?player_id={player_id}&x=0&y=0")
        checks.append(_chk("game_tile_explain", st == 200, f"st={st}"))
    else:
        checks.append(_chk("game_profile", False, "no player_id"))
        checks.append(_chk("game_tile_explain", False, "no player_id"))

    st, exp = _http(game_base, "GET", "/api/game/export?stage=MVP_READY")
    checks.append(_chk("game_export_proof", st == 200 and isinstance(exp, dict)
                       and bool(exp.get("schema")), f"st={st}"))

    # --- Studio ---
    st, _ = _http(studio_base, "GET", "/health")
    checks.append(_chk("studio_health", st == 200, f"st={st}"))

    st, catalog = _http(studio_base, "GET", "/catalog")
    templates = (catalog or {}).get("templates") if isinstance(catalog, dict) else None
    featured = str((catalog or {}).get("featured_template_id") or "") if isinstance(catalog, dict) else ""
    checks.append(_chk("studio_catalog", st == 200 and bool(templates), f"st={st}"))

    if featured:
        st, order = _http(studio_base, "POST", "/studio/order/create",
                          body={"template_id": featured, "options": {}})
        oid = str((order or {}).get("order_id") or "") if isinstance(order, dict) else ""
        checks.append(_chk("studio_demo_order", st == 200 and bool(oid), f"st={st} order={oid}"))
    else:
        checks.append(_chk("studio_demo_order", False, "no featured template"))

    # --- Ops auth (only when an ops key is provided) ---
    if ops_key:
        st_no, _ = _http(game_base, "GET", "/api/ops/outbox_since?cursor=0&limit=3")
        checks.append(_chk("ops_blocked_without_key", st_no in (401, 403), f"st={st_no}"))
        st_yes, _ = _http(game_base, "GET", "/api/ops/outbox_since?cursor=0&limit=3",
                          headers={"X-Aurion-API-Key": ops_key})
        checks.append(_chk("ops_allowed_with_key", st_yes == 200, f"st={st_yes}"))
    else:
        checks.append(_chk("ops_auth_checked", True, "skipped (no ops_key provided)"))

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "aurion_online_smoke_v1",
        "ok": len(failed) == 0,
        "verdict": "AURION_ONLINE_SMOKE_PASS" if not failed else "AURION_ONLINE_SMOKE_FAIL",
        "game_base": game_base,
        "studio_base": studio_base,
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
    p.add_argument("--game-base", default="http://127.0.0.1:8098")
    p.add_argument("--studio-base", default="http://127.0.0.1:8080")
    p.add_argument("--ops-key", default=None)
    p.add_argument("--report", default=str(ROOT / "reports" / "aurion_online_smoke.json"))
    a = p.parse_args()
    doc = run_smoke(
        game_base=a.game_base, studio_base=a.studio_base, ops_key=a.ops_key,
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if doc["ok"] else 1)
