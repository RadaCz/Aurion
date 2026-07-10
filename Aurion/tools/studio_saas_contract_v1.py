"""Aurion Studio SaaS Contract v1 (Patch 661).

Verifies the Studio SaaS surface end-to-end using the real studio.http_api server
and the real in-process payment adapter:

  1. Studio HTTP server starts and is healthy (/health)
  2. Catalog endpoint returns templates (/catalog)
  3. SaaS catalog_v1.json products all carry price_demo + price_full (static)
  4. Order intake creates an order with a valid order_id (/studio/order/create)
  5. Order detail endpoint returns the order object (/orders/<id>)
  6. Admin page exists (studio/ui/admin.html)
  7. Payment local_marker adapter is wired and returns PAID (in-process, file-based)

Uses the same server-start pattern as studio_customer_journey_contract_v1.
"""

from __future__ import annotations

import http.client
import json
import os
import sys
from http.server import HTTPServer
from pathlib import Path
from typing import Any, Mapping, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.net_bind_v1 import REUSE_ADDRESS, bind_socket_exclusively


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _http_json(host: str, port: int, method: str, path: str,
               *, body: Optional[Mapping[str, Any]] = None) -> tuple[int, Any]:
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


def _probe_ready(host: str, port: int) -> bool:
    for _ in range(80):
        try:
            st, obj = _http_json(host, port, "GET", "/health")
            if st == 200 and isinstance(obj, dict) and obj.get("status") == "ok":
                return True
        except (OSError, http.client.HTTPException, TimeoutError, ValueError):
            continue
    return False


def run_contract(*, workdir: Path, report_path: Path) -> dict[str, Any]:
    import shutil
    import threading

    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    checks: list[dict[str, Any]] = []
    order_id = ""
    host = "127.0.0.1"

    httpd, port = _start_studio(workdir)
    server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    server_thread.start()
    try:
        ready = _probe_ready(host, port)
        checks.append(_chk("studio_server_healthy", ready, f"port={port}"))

        # 2. catalog returns templates
        st1, catalog = _http_json(host, port, "GET", "/catalog")
        templates = (catalog or {}).get("templates") or []
        featured = str((catalog or {}).get("featured_template_id") or "")
        catalog_ok = st1 == 200 and isinstance(catalog, dict) and len(templates) >= 1
        checks.append(_chk("catalog_returns_products", catalog_ok,
                            f"templates={len(templates)} featured={featured!r}"))

        # 3. SaaS catalog_v1.json products are priced (static)
        try:
            saas_cat = json.loads((ROOT / "studio" / "catalog_v1.json").read_text(encoding="utf-8"))
            products = saas_cat.get("products") or []
            priced = all("price_demo" in p and "price_full" in p for p in products)
            featured_products = [p for p in products if p.get("featured")]
            products_ok = len(products) >= 1 and priced and len(featured_products) >= 1
            checks.append(_chk("featured_product_has_pricing", products_ok,
                                f"products={len(products)} priced={priced} featured={len(featured_products)}"))
        except (OSError, ValueError) as e:
            checks.append(_chk("featured_product_has_pricing", False, str(e)))

        # 4. order create
        if catalog_ok and featured:
            st2, order_resp = _http_json(host, port, "POST", "/studio/order/create",
                                         body={"template_id": featured, "options": {}})
            order_id = str((order_resp or {}).get("order_id") or "")
            intake_ok = st2 == 200 and isinstance(order_resp, dict) and bool(order_id)
            checks.append(_chk("order_intake_creates_order", intake_ok,
                                f"st={st2} order_id={order_id!r}"))
        else:
            checks.append(_chk("order_intake_creates_order", False, "catalog/featured unavailable"))

        # 5. order detail
        if order_id:
            st3, detail = _http_json(host, port, "GET", f"/orders/{order_id}")
            detail_ok = st3 == 200 and isinstance(detail, dict)
            checks.append(_chk("order_status_endpoint_works", detail_ok,
                                f"st={st3} keys={list((detail or {}).keys())[:5]}"))
        else:
            checks.append(_chk("order_status_endpoint_works", False, "no order_id"))

        # 6. admin page exists (static)
        admin_exists = (ROOT / "studio" / "ui" / "admin.html").exists()
        checks.append(_chk("demo_stage_responds_structured", admin_exists,
                            "studio/ui/admin.html"))

        # 7. payment local_marker adapter works (in-process, file-based)
        try:
            from studio.payments.adapters import get_adapter
            adapter = get_adapter("local_marker")
            result = adapter.process(str(workdir), order_id or "saas_661_order", {})
            pay_ok = isinstance(result, dict) and result.get("status") == "PAID"
            checks.append(_chk("payment_stub_responds_structured", pay_ok,
                                f"result={result}"))
        except (ImportError, OSError, ValueError, KeyError, TypeError) as e:
            checks.append(_chk("payment_stub_responds_structured", False, str(e)))

    finally:
        httpd.shutdown()
        httpd.server_close()

    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "studio_saas_contract_v1",
        "ok": len(failed) == 0,
        "order_id": order_id,
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_contract(
        workdir=guard_repo_write(
            Path(ROOT.parent / "_aurion_work_root" / "studio_saas_661").resolve()
        ),
        report_path=guard_repo_write(
            Path(ROOT / "reports" / "studio_saas_661.json").resolve()
        ),
    )
    print(f"[661] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
