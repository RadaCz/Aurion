"""Aurion Portal Integration Proof v1.

Purpose
-------
Start an ephemeral Game API server and verify that the portal integration
points are accessible:

  step 01: api_health        GET /api/health → {"status": "ok"}
  step 02: portal_index      GET / → serves HTML (portal root)
  step 03: game_launcher     GET /game/index.html → serves launcher HTML, no CDN fonts
  step 04: guest_start_ref   launcher HTML contains /api/game/beta/start
  step 05: beta_start        POST /api/game/beta/start → {"ok": true}
  step 06: api_game_health   GET /api/game/health → tick field present

Writes a JSON proof report.

Exit codes:
  0 — all steps ok
  1 — one or more steps failed
  2 — exception / server startup failure
"""

from __future__ import annotations

import argparse
import http.client
import json
import shutil
import sys
import threading
from pathlib import Path
from typing import Any, Mapping, MutableSequence, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from clients.game_api.service import _ServerConfig, create_server
from game.mvp.tick_runner import init_workdir

_SEED = 1
_PORTAL_WEB_ROOT = ROOT / "aurion_web"


def _http_text(host: str, port: int, method: str, path: str, *, timeout: int = 10) -> tuple[int, str, dict[str, str]]:
    conn = http.client.HTTPConnection(host, int(port), timeout=timeout)
    try:
        conn.request(str(method).upper(), path)
        resp = conn.getresponse()
        raw = resp.read()
        hdrs = {str(k).lower(): str(v) for k, v in resp.getheaders()}
        try:
            text = raw.decode("utf-8", errors="replace")
        except UnicodeDecodeError:
            text = ""
        return int(resp.status), text, hdrs
    finally:
        conn.close()


def _http_json(host: str, port: int, method: str, path: str, *, body: Optional[Mapping[str, Any]] = None, timeout: int = 10) -> tuple[int, Any, dict[str, str]]:
    headers: dict[str, str] = {"Accept": "application/json"}
    data: Optional[bytes] = None
    if body is not None:
        data = canonical_dumps(dict(body)).encode("utf-8")
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection(host, int(port), timeout=timeout)
    try:
        conn.request(str(method).upper(), path, body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        hdrs = {str(k).lower(): str(v) for k, v in resp.getheaders()}
        try:
            obj = json.loads(raw.decode("utf-8")) if raw else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            obj = {}
        return int(resp.status), obj, hdrs
    finally:
        conn.close()


def _probe_ready(host: str, port: int) -> None:
    last_err: Optional[BaseException] = None
    for _ in range(80):
        try:
            st, obj, _ = _http_json(host, port, "GET", "/api/health", timeout=1)
            if st == 200 and isinstance(obj, dict) and obj.get("status") == "ok":
                return
        except (OSError, http.client.HTTPException, TimeoutError, ValueError) as e:
            last_err = e
    raise RuntimeError(f"Game API not ready at {host}:{port}; last={last_err!r}")


def _record(steps: MutableSequence[dict[str, Any]], name: str, ok: bool, detail: str = "") -> None:
    steps.append({
        "name": str(name),
        "step_status": "ok" if ok else "fail",
        "detail": str(detail),
    })


def run_portal_sequence(host: str, port: int) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []

    # 01: api_health
    st, obj, _ = _http_json(host, port, "GET", "/api/health")
    ok1 = st == 200 and isinstance(obj, dict) and obj.get("status") == "ok"
    _record(steps, "api_health", ok1, f"status={st}" if not ok1 else "")
    if not ok1:
        raise RuntimeError("api_health failed")

    # 02: portal_index (root)
    st2, body2, _ = _http_text(host, port, "GET", "/")
    ok2 = st2 in (200, 301, 302, 304) and len(body2) > 0
    _record(steps, "portal_index", ok2, f"http_status={st2} body_len={len(body2)}")

    # 03: game_launcher
    st3, body3, _ = _http_text(host, port, "GET", "/game/index.html")
    has_html = st3 == 200 and "<html" in body3.lower()
    no_cdn = "fonts.googleapis.com" not in body3.lower()
    ok3 = has_html and no_cdn
    _record(
        steps, "game_launcher", ok3,
        f"http={st3} has_html={has_html} no_cdn={no_cdn}",
    )

    # 04: guest_start_ref in launcher
    has_beta = "/api/game/beta/start" in body3
    _record(steps, "guest_start_ref", has_beta, "" if has_beta else "beta/start not found in launcher HTML")

    # 05: beta_start
    st5, obj5, _ = _http_json(
        host, port, "POST", "/api/game/beta/start",
        body={"client": "portal_proof_v1", "scan_radius": 2, "version": "v605"},
    )
    ok5 = st5 == 200 and isinstance(obj5, dict) and obj5.get("ok") is True
    _record(steps, "beta_start", ok5, f"http={st5} ok={obj5.get('ok') if isinstance(obj5, dict) else '?'}")

    # 06: api_game_health
    st6, obj6, _ = _http_json(host, port, "GET", "/api/game/health")
    ok6 = st6 == 200 and isinstance(obj6, dict) and "tick" in obj6
    _record(steps, "api_game_health", ok6, f"http={st6} tick={'tick' in obj6 if isinstance(obj6, dict) else '?'}")

    failed = [s["name"] for s in steps if s["step_status"] == "fail"]
    return {
        "schema": "portal_integration_proof_v1",
        "ok": len(failed) == 0,
        "steps": steps,
        "failed_steps": failed,
    }


def run_proof(
    *,
    workdir: Path,
    report_path: Path,
    reset_workdir: bool = False,
    web_root: Optional[Path] = None,
) -> dict[str, Any]:
    if reset_workdir and workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    if not (workdir / "world.json").exists():
        init_workdir(str(workdir), seed=_SEED, season_length_ticks=1000)

    wr = web_root if web_root is not None else _PORTAL_WEB_ROOT
    cfg = _ServerConfig(workdir=str(workdir), web_root=Path(wr).resolve() if wr.exists() else None)
    httpd, port = create_server(cfg, host="127.0.0.1", port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        _probe_ready("127.0.0.1", port)
        doc = run_portal_sequence("127.0.0.1", port)
    finally:
        httpd.shutdown()
        httpd.server_close()
        t.join(timeout=2.0)

    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Portal Integration Proof v1")
    parser.add_argument("--workdir", default=str(ROOT / "tmp" / "portal_integration_proof_v1"))
    parser.add_argument("--report", default=str(ROOT / "reports" / "portal_integration_proof_v1.json"))
    parser.add_argument(
        "--no-reset-workdir",
        action="store_true",
        help="Reuse the portal proof workdir instead of recreating it.",
    )
    args = parser.parse_args(argv)

    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        workdir = guard_repo_write(Path(str(args.workdir)).resolve())
        doc = run_proof(
            workdir=workdir,
            report_path=report_path,
            reset_workdir=not bool(args.no_reset_workdir),
        )
        print(f"[PORTAL_PROOF] ok={doc['ok']}  failed={doc['failed_steps']}")
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, http.client.HTTPException) as exc:
        print(f"[PORTAL_PROOF] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
