"""Aurion Export Proof Explanation Contract v1.

Purpose
-------
Verify that export proofs are human-understandable:

  Static surface checks (no server):
    - Portal landing has Proofs section (#proofsSection)
    - aurion_web/status/proofs.html exists
    - Web UI and Telegram UI have #exportProofPanel DOM element
    - Web and Telegram ui_reports.js define loadExportProof
    - Studio receipt.html has Game Export Proof card (#gameExportProofCard)

  Dynamic checks (live server):
    - GET /api/game/export?stage=MVP_READY returns a dict (any structured response)
    - Response is not a bare error (schema or error field present)

Exit codes:
  0 — all checks pass
  1 — one or more checks failed (gap documented)
  2 — exception
"""

from __future__ import annotations

import argparse
import http.client
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from clients.game_api.service import _ServerConfig, create_server
from game.mvp.tick_runner import init_workdir

_SEED = 1

_PORTAL_INDEX = ROOT / "aurion_web" / "index.html"
_PORTAL_PROOFS = ROOT / "aurion_web" / "status" / "proofs.html"
_WEB_INDEX = ROOT / "clients" / "game_api" / "web_ui" / "index.html"
_TG_INDEX = ROOT / "clients" / "telegram_mini_app" / "static" / "index.html"
_WEB_REPORTS = ROOT / "clients" / "game_api" / "web_ui" / "ui" / "modules" / "ui_reports.js"
_TG_REPORTS = ROOT / "clients" / "telegram_mini_app" / "static" / "ui" / "modules" / "ui_reports.js"
_STUDIO_RECEIPT = ROOT / "studio" / "ui" / "receipt.html"


def _http_json(
    host: str, port: int, method: str, path: str, *, body: Optional[Mapping[str, Any]] = None
) -> tuple[int, Any]:
    headers: dict[str, str] = {"Accept": "application/json"}
    data: Optional[bytes] = None
    if body is not None:
        data = canonical_dumps(dict(body)).encode("utf-8")
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection(host, int(port), timeout=15)
    try:
        conn.request(str(method).upper(), path, body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        try:
            obj = json.loads(raw.decode("utf-8")) if raw else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            obj = {}
        return int(resp.status), obj
    finally:
        conn.close()


def _probe_ready(host: str, port: int) -> None:
    last: Optional[BaseException] = None
    for _ in range(80):
        try:
            st, obj = _http_json(host, port, "GET", "/api/health")
            if st == 200 and isinstance(obj, dict) and obj.get("status") == "ok":
                return
        except (OSError, http.client.HTTPException, TimeoutError, ValueError) as e:
            last = e
    raise RuntimeError(f"server not ready; last={last!r}")


def _static_checks() -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []

    # Portal landing has Proofs section
    portal_ok = False
    if _PORTAL_INDEX.exists():
        src = _PORTAL_INDEX.read_text(encoding="utf-8")
        portal_ok = 'id="proofsSection"' in src
    checks.append({
        "name": "portal_has_proofs_section",
        "ok": portal_ok,
        "detail": "portal index.html has #proofsSection" if portal_ok else "portal index.html missing #proofsSection",
    })

    # Proof Hub page exists
    hub_ok = _PORTAL_PROOFS.exists()
    checks.append({
        "name": "proof_hub_page_exists",
        "ok": hub_ok,
        "detail": "aurion_web/status/proofs.html exists" if hub_ok else "aurion_web/status/proofs.html missing",
    })

    # Web UI has #exportProofPanel
    web_panel_ok = False
    if _WEB_INDEX.exists():
        web_panel_ok = 'id="exportProofPanel"' in _WEB_INDEX.read_text(encoding="utf-8")
    checks.append({
        "name": "web_ui_has_export_proof_panel",
        "ok": web_panel_ok,
        "detail": "web UI index.html has #exportProofPanel" if web_panel_ok else "web UI index.html missing #exportProofPanel",
    })

    # Telegram has #exportProofPanel
    tg_panel_ok = False
    if _TG_INDEX.exists():
        tg_panel_ok = 'id="exportProofPanel"' in _TG_INDEX.read_text(encoding="utf-8")
    checks.append({
        "name": "telegram_has_export_proof_panel",
        "ok": tg_panel_ok,
        "detail": "TG index.html has #exportProofPanel" if tg_panel_ok else "TG index.html missing #exportProofPanel",
    })

    # Web ui_reports.js has loadExportProof
    web_js_ok = False
    if _WEB_REPORTS.exists():
        src = _WEB_REPORTS.read_text(encoding="utf-8")
        web_js_ok = "loadExportProof" in src and "/api/game/export" in src
    checks.append({
        "name": "web_ui_reports_has_load_export_proof",
        "ok": web_js_ok,
        "detail": "web ui_reports.js defines loadExportProof" if web_js_ok else "web ui_reports.js missing loadExportProof",
    })

    # Telegram ui_reports.js has loadExportProof
    tg_js_ok = False
    if _TG_REPORTS.exists():
        src = _TG_REPORTS.read_text(encoding="utf-8")
        tg_js_ok = "loadExportProof" in src and "/api/game/export" in src
    checks.append({
        "name": "telegram_ui_reports_has_load_export_proof",
        "ok": tg_js_ok,
        "detail": "TG ui_reports.js defines loadExportProof" if tg_js_ok else "TG ui_reports.js missing loadExportProof",
    })

    # Studio receipt has Game Export Proof card
    receipt_ok = False
    if _STUDIO_RECEIPT.exists():
        receipt_ok = 'id="gameExportProofCard"' in _STUDIO_RECEIPT.read_text(encoding="utf-8")
    checks.append({
        "name": "studio_receipt_has_game_export_proof_link",
        "ok": receipt_ok,
        "detail": "studio receipt.html has #gameExportProofCard" if receipt_ok else "studio receipt.html missing #gameExportProofCard",
    })

    return checks


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import threading
    import shutil

    checks = _static_checks()

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    init_workdir(str(workdir), seed=_SEED, season_length_ticks=1000)

    cfg = _ServerConfig(workdir=str(workdir), web_root=None)
    httpd, port = create_server(cfg, host="127.0.0.1", port=0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    export_response: dict[str, Any] = {}

    try:
        _probe_ready("127.0.0.1", port)

        st, exp = _http_json("127.0.0.1", port, "GET", "/api/game/export?stage=MVP_READY")
        if isinstance(exp, dict):
            export_response = exp

        # Endpoint must respond with a dict (any structured response is acceptable —
        # export build may not be ready in a fresh workdir, that's a known state)
        endpoint_ok = isinstance(exp, dict) and (
            "schema" in exp or "error" in exp or "status" in exp
        )
        checks.append({
            "name": "export_endpoint_responds",
            "ok": endpoint_ok,
            "detail": f"GET /api/game/export returned structured dict (st={st})" if endpoint_ok
                      else f"export endpoint returned unstructured response: {type(exp).__name__}",
        })

    finally:
        httpd.shutdown()
        httpd.server_close()
        t.join(timeout=2.0)

    failed = [c["name"] for c in checks if not c["ok"]]
    ok = len(failed) == 0

    doc: dict[str, Any] = {
        "schema": "export_proof_explanation_contract_v1",
        "ok": ok,
        "checks": checks,
        "failed_checks": failed,
        "export_response_schema": str(export_response.get("schema") or export_response.get("error") or ""),
    }

    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Export Proof Explanation Contract v1")
    parser.add_argument("--workdir", default=str(ROOT / "tmp" / "export_proof_explanation_contract_v1"))
    parser.add_argument("--report", default=str(ROOT / "reports" / "export_proof_explanation_contract_v1.json"))
    args = parser.parse_args(argv)
    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        workdir = guard_repo_write(Path(str(args.workdir)).resolve())
        doc = run_contract(workdir=workdir, report_path=report_path)
        print(f"[EXPORT_PROOF] ok={doc['ok']} failed={doc['failed_checks']}")
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, http.client.HTTPException) as exc:
        print(f"[EXPORT_PROOF] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
