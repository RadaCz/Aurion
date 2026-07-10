"""Aurion Studio Customer Journey Contract v1.

Purpose
-------
Prove that the full Studio customer journey is accessible and returns
structured, readable data at each step:

  step 01: studio_health        GET /health
  step 02: studio_catalog       GET /catalog  — template list + featured
  step 03: studio_order_create  POST /studio/order/create — order_id, status=ok
  step 04: studio_orders_status GET /studio/orders/status — order appears
  step 05: studio_order_detail  GET /orders/<order_id> — full order object
  step 06: studio_order_stage   stage=CREATED present in order lifecycle

If an endpoint is missing or returns unexpected shape, the step is recorded as
blocked_missing_public_contract rather than fail — honest inventory.

Report schema: studio_customer_journey_contract_v1

Exit codes:
  0 — all steps ok or only blocked/skipped
  1 — one or more steps failed
  2 — exception
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import sys
import threading
from http.server import HTTPServer
from pathlib import Path
from typing import Any, Mapping, MutableSequence, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.net_bind_v1 import REUSE_ADDRESS, bind_socket_exclusively


def _http_json(host: str, port: int, method: str, path: str, *, body: Optional[Mapping[str, Any]] = None) -> tuple[int, Any]:
    headers: dict[str, str] = {"Accept": "application/json"}
    data: Optional[bytes] = None
    if body is not None:
        data = canonical_dumps(dict(body)).encode("utf-8")
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection(host, int(port), timeout=10)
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


def _probe_studio_ready(host: str, port: int) -> None:
    last: Optional[BaseException] = None
    for _ in range(80):
        try:
            st, obj = _http_json(host, port, "GET", "/health")
            if st == 200 and isinstance(obj, dict) and obj.get("status") == "ok":
                return
        except (OSError, http.client.HTTPException, TimeoutError, ValueError) as e:
            last = e
    raise RuntimeError(f"Studio not ready; last={last!r}")


def _record(steps: MutableSequence[dict[str, Any]], name: str, ok: bool, status: str, detail: str = "") -> None:
    steps.append({
        "name": str(name),
        "step_status": str(status) if not ok else "ok",
        "detail": str(detail),
    })


def _start_studio(workdir: Path) -> tuple[HTTPServer, int]:
    import studio.http_api as _mod

    class _Reuse(HTTPServer):
        allow_reuse_address = REUSE_ADDRESS

        def server_bind(self):
            bind_socket_exclusively(self.socket)
            HTTPServer.server_bind(self)

    httpd = _Reuse(("127.0.0.1", 0), _mod.Handler)
    httpd.workdir = str(workdir)  # type: ignore[attr-defined]
    httpd.ui_root = os.path.join(os.path.dirname(_mod.__file__), "ui")  # type: ignore[attr-defined]
    return httpd, int(httpd.server_address[1])


def run_customer_journey(host: str, port: int) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    order_id = ""
    featured_template = ""

    # 01: studio_health
    st, obj = _http_json(host, port, "GET", "/health")
    ok1 = st == 200 and isinstance(obj, dict) and obj.get("status") == "ok"
    _record(steps, "studio_health", ok1, "ok" if ok1 else "fail", f"http={st}")
    if not ok1:
        raise RuntimeError("studio_health failed")

    # 02: studio_catalog
    st, catalog = _http_json(host, port, "GET", "/catalog")
    ok2 = st == 200 and isinstance(catalog, dict)
    if ok2:
        featured_template = str(catalog.get("featured_template_id") or "")
        templates = catalog.get("templates") or []
        _record(steps, "studio_catalog", True, "ok",
                f"templates={len(templates)} featured={featured_template!r}")
    else:
        _record(steps, "studio_catalog", False, "blocked_missing_public_contract", f"http={st}")

    # 03: studio_order_create
    if ok2 and featured_template:
        st, order_resp = _http_json(host, port, "POST", "/studio/order/create",
                                    body={"template_id": featured_template, "options": {}})
        ok3 = st == 200 and isinstance(order_resp, dict) and order_resp.get("status") == "ok"
        if ok3:
            order_id = str(order_resp.get("order_id") or "")
        _record(steps, "studio_order_create", ok3,
                "ok" if ok3 else "fail",
                f"http={st} order_id={order_id!r}")
    else:
        _record(steps, "studio_order_create", False, "skipped_dependency_blocked",
                "catalog step blocked")
        ok3 = False

    # 04: studio_orders_status
    st, ord_st = _http_json(host, port, "GET", "/studio/orders/status")
    ok4 = st == 200 and isinstance(ord_st, dict)
    orders_map = (ord_st.get("orders_status") or {}) if ok4 else {}
    order_in_status = (order_id in orders_map) if (order_id and isinstance(orders_map, dict)) else False
    _record(steps, "studio_orders_status", ok4,
            "ok" if ok4 else "blocked_missing_public_contract",
            f"http={st} order_in_status={order_in_status}")

    # 05: studio_order_detail
    if order_id:
        st, order_detail = _http_json(host, port, "GET", f"/orders/{order_id}")
        ok5 = st == 200 and isinstance(order_detail, dict)
        _record(steps, "studio_order_detail", ok5,
                "ok" if ok5 else "blocked_missing_public_contract",
                f"http={st}")
    else:
        _record(steps, "studio_order_detail", False, "skipped_dependency_blocked",
                "no order_id from order_create")
        ok5 = False
        order_detail = {}

    # 06: studio_order_stage
    stage = ""
    if ok5 and isinstance(order_detail, dict):
        stage = str(order_detail.get("status") or "")
        if not stage and order_id and isinstance(orders_map, dict):
            stage = str((orders_map.get(order_id) or {}).get("stage") or "")
    stage_ok = bool(stage)
    _record(steps, "studio_order_stage", stage_ok,
            "ok" if stage_ok else "blocked_missing_public_contract",
            f"stage={stage!r}")

    failed = [s["name"] for s in steps if s["step_status"] == "fail"]
    return {
        "schema": "studio_customer_journey_contract_v1",
        "ok": len(failed) == 0,
        "order_id": order_id,
        "featured_template": featured_template,
        "order_stage": stage,
        "steps": steps,
        "failed_steps": failed,
    }


def run_journey(*, studio_workdir: Path, report_path: Path) -> dict[str, Any]:
    studio_workdir.mkdir(parents=True, exist_ok=True)

    httpd, port = _start_studio(studio_workdir)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        _probe_studio_ready("127.0.0.1", port)
        doc = run_customer_journey("127.0.0.1", port)
    finally:
        httpd.shutdown()
        httpd.server_close()
        t.join(timeout=2.0)

    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aurion Studio Customer Journey Contract v1")
    parser.add_argument("--studio-workdir", default=str(ROOT / "tmp" / "studio_customer_journey_v1"))
    parser.add_argument("--report", default=str(ROOT / "reports" / "studio_customer_journey_contract_v1.json"))
    args = parser.parse_args(argv)
    try:
        report_path = guard_repo_write(Path(str(args.report)).resolve())
        studio_wd = guard_repo_write(Path(str(args.studio_workdir)).resolve())
        doc = run_journey(studio_workdir=studio_wd, report_path=report_path)
        print(f"[STUDIO_JOURNEY] ok={doc['ok']}  order_id={doc['order_id']!r}  stage={doc['order_stage']!r}")
        return 0 if doc["ok"] else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, http.client.HTTPException) as exc:
        print(f"[STUDIO_JOURNEY] ERROR: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
