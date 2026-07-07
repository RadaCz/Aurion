"""STUDIO_FIRST_WORKING_AUTOMATION gate.

End-to-end proof on a fresh isolated workdir, auth ON, real local HTTP stack
+ a local mock n8n receiver (NOT real n8n):

  customer intake -> run -> operator review+approve -> pay -> finalize ->
  dispatch -> exactly one signed webheck delivery -> customer DELIVERED ->
  duplicate dispatch has no second effect -> restart preserves DELIVERED ->
  temporary failure retried once to success -> foreign customer / bad origin
  refused -> no path/token/exception leak -> reload restores status ->
  final ZIP verifies and contains customer_outputs/*.

Run from repo root:
  python -m tools.studio_first_working_automation_gate_v1

Verdict on success: STUDIO_FIRST_WORKING_AUTOMATION_PASS
"""

from __future__ import annotations

import json
import os
import socket
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.path_policy import guard_repo_write

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads(
    (REPO_ROOT / "studio" / "templates" / "client_intake_agent_v1" / "sample_input.json").read_text(encoding="utf-8")
)
SECRET = "gate_shared_secret_v1"

CHECKS: List[Tuple[str, bool, str]] = []
_ERR_BODIES: List[str] = []


def _check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))


def _free_port() -> int:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()


def _req(base, path, method="GET", body=None, token="", origin=None):
    data = json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8") if body is not None else None
    r = urllib.request.Request(base + path, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", "Bearer " + token)
    if origin is not None:
        r.add_header("Origin", origin)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return int(resp.status), resp.read()
    except urllib.error.HTTPError as e:
        raw = e.read()
        _ERR_BODIES.append(raw.decode("utf-8", errors="replace"))
        return int(e.code), raw


def _jreq(base, path, method="GET", body=None, token="", origin=None):
    st, raw = _req(base, path, method, body, token, origin)
    try:
        return st, json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return st, {}


def _wait(base):
    for _ in range(60):
        try:
            if _req(base, "/health")[0] == 200:
                return True
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(0.1)
    return False


def _login(base, uid, pw):
    _, j = _jreq(base, "/auth/login", "POST", {"user_id": uid, "password": pw})
    return j["token"]


def _reviewed_approve(base, owner, oid, tok):
    st, pk = _jreq(base, f"/agent/operator/orders/{owner}/{oid}/review", token=tok)
    assert st == 200, pk
    body = {"review_ack": True, "expected_run_id": pk["run_id"],
            "expected_contract_sha256": pk["contract_sha256"],
            "expected_outputs_manifest_sha256": pk["outputs_manifest_sha256"]}
    return _jreq(base, f"/agent/operator/orders/{owner}/{oid}/approve", "POST", body, tok)


def _serve(wd, port):
    from studio.http_api import serve
    threading.Thread(target=serve, args=(wd, "127.0.0.1", port), daemon=True).start()


def _browser_evidence(base, cust, cust_pw, admin, admin_pw, delivered_oid):
    import re
    from playwright.sync_api import Error as PlaywrightError, sync_playwright

    # Guard the screenshot output dir stays inside the repo's allowed write tree.
    shots = guard_repo_write(REPO_ROOT / "reports" / "first_working_automation_ui")
    shots.mkdir(parents=True, exist_ok=True)

    def _strip(route):
        route.continue_(url=re.sub(r"^(http://127\.0\.0\.1:\d+)/studio(?=/|$)", r"\1", route.request.url, count=1))

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.route("**/studio/**", _strip)

        # customer: delivered automation status for the delivered order
        page.goto(f"{base}/ui/customer.html?order_id={delivered_oid}")
        page.fill("#auth_user", cust)
        page.fill("#auth_pass", cust_pw)
        page.click("#auth_login")
        page.wait_for_selector("#template option", state="attached", timeout=15000)
        page.select_option("#template", "client_intake_agent")
        page.wait_for_selector("#agent_card", state="visible", timeout=10000)
        # Restore the order (?order_id=) exactly like a customer reload does.
        page.evaluate("() => restoreLastOrder()")
        try:
            page.wait_for_function(
                "() => document.getElementById('agent_action_pill').textContent.includes('Delivered')",
                timeout=15000)
        except PlaywrightError:
            # Delivered pill did not settle in time — evidence screenshot still
            # captures the current state; not fatal to the gate.
            pass
        page.screenshot(path=str(shots / "customer_delivered_desktop_1280.png"), full_page=True)
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(200)
        page.screenshot(path=str(shots / "customer_delivered_mobile_390.png"), full_page=True)
        page.set_viewport_size({"width": 360, "height": 800})
        page.wait_for_timeout(200)
        page.screenshot(path=str(shots / "customer_delivered_mobile_360.png"), full_page=True)

        # operator: action detail in the drawer
        page.set_viewport_size({"width": 1280, "height": 800})
        page.evaluate("() => sessionStorage.clear()")
        page.goto(f"{base}/ui/operator.html")
        page.fill("#login_user", admin)
        page.fill("#login_pass", admin_pw)
        page.click("#login_btn")
        page.wait_for_selector("#queue_card", state="visible", timeout=15000)
        page.click(".filters button[data-filter='all']")
        page.wait_for_function("() => document.getElementById('queue_rows').childElementCount > 0", timeout=15000)
        page.locator("#queue_rows .qrow", has_text=delivered_oid).first.click()
        page.wait_for_selector("#drawer", state="visible", timeout=10000)
        page.wait_for_timeout(500)
        page.screenshot(path=str(shots / "operator_action_detail_desktop_1280.png"), full_page=True)
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(200)
        page.screenshot(path=str(shots / "operator_action_detail_mobile_390.png"), full_page=True)
        browser.close()
    print("browser evidence written to", shots)


def main() -> int:
    CHECKS.clear()
    _ERR_BODIES.clear()
    from studio.auth import create_user
    from studio.delivery.agent_delivery_bundle_v1 import verify_agent_delivery_bundle
    from tools.mock_n8n_receiver_v1 import MockReceiver

    rx = MockReceiver(secret=SECRET)
    rx.start()
    os.environ["AURION_STUDIO_WEBHOOK_URL"] = rx.url
    os.environ["AURION_STUDIO_WEBHOOK_SECRET"] = SECRET

    tmp = tempfile.mkdtemp(prefix="D_secret_")  # path with 'secret' to catch leaks
    wd = str(tmp)
    try:
        create_user(wd, "novum", "pw_customer_1", roles=["user"])
        create_user(wd, "operator", "pw_admin_1", roles=["admin", "user"])
        create_user(wd, "intruder", "pw_intruder_1", roles=["user"])
        port = _free_port()
        _serve(wd, port)
        base = f"http://127.0.0.1:{port}"
        _check("server_up", _wait(base))

        tok_c = _login(base, "novum", "pw_customer_1")
        tok_o = _login(base, "operator", "pw_admin_1")
        tok_x = _login(base, "intruder", "pw_intruder_1")

        oid = "auto_o1"
        st, j = _jreq(base, "/intake", "POST",
                      {"order_id": oid, "product_id": "client_intake_agent_v1",
                       "options": {"business_name": "Novum Web Studio"}}, tok_c)
        _check("intake_created", st == 200 and j.get("status") == "ok")
        st, j = _jreq(base, f"/agent/orders/{oid}/run", "POST", {"intake": SAMPLE}, tok_c)
        _check("run_pass", st == 200 and j.get("verdict") == "AGENT_RUN_PASS", str(j)[:150])

        # dispatch before approval -> rejected, no action created
        st, j = _jreq(base, f"/agent/orders/{oid}/dispatch", "POST", {}, tok_c)
        _check("dispatch_before_approval_rejected", st == 409 and j.get("code") == "approval_required", str(j))
        actions_dir = os.path.join(wd, "users", "novum", ".aurion", "status", "agent_actions")
        _check("no_action_created_before_approval", not os.path.isdir(actions_dir) or not sorted(os.listdir(actions_dir)))

        # operator reviewed approval
        st, j = _reviewed_approve(base, "novum", oid, tok_o)
        _check("operator_approved", st == 200 and j.get("approved") is True, str(j))

        # payment + finalize (existing pilot adapter)
        st, j = _jreq(base, "/pay", "POST", {"order_id": oid, "adapter": "local_marker", "payload": {}}, tok_c)
        _check("payment_marked", st == 200 and j.get("status") == "ok")
        st, j = _jreq(base, f"/agent/orders/{oid}/finalize", "POST", {}, tok_c)
        _check("finalized", st == 200 and j.get("status") == "ok", str(j)[:150])

        # dispatch -> exactly one signed delivery, DELIVERED
        st, j = _jreq(base, f"/agent/orders/{oid}/dispatch", "POST", {}, tok_c)
        _check("dispatch_delivered", st == 200 and (j.get("action") or {}).get("status") == "delivered", str(j)[:200])
        st, j = _jreq(base, f"/agent/orders/{oid}/action-status", token=tok_c)
        _check("customer_status_delivered", (j.get("action") or {}).get("status") == "delivered")
        # exactly one signed effect on the receiver
        action_id = None
        for fn in sorted(os.listdir(actions_dir)):
            rec = json.loads(Path(actions_dir, fn).read_text(encoding="utf-8"))
            action_id = rec["action_id"]
        _check("receiver_exactly_one_effect", rx.effect_count.get(action_id) == 1, str(rx.effect_count))

        # duplicate dispatch -> no second effect
        st, j = _jreq(base, f"/agent/orders/{oid}/dispatch", "POST", {}, tok_c)
        _check("duplicate_dispatch_no_second_effect",
               st == 200 and j.get("duplicate") is True and rx.effect_count.get(action_id) == 1, str(j)[:150])

        # restart preserves DELIVERED (new server, same persistent workdir)
        port2 = _free_port()
        _serve(wd, port2)
        base2 = f"http://127.0.0.1:{port2}"
        _check("restart_server_up", _wait(base2))
        tok_c2 = _login(base2, "novum", "pw_customer_1")
        st, j = _jreq(base2, f"/agent/orders/{oid}/action-status", token=tok_c2)
        _check("restart_preserves_delivered", (j.get("action") or {}).get("status") == "delivered", str(j)[:150])
        # re-dispatch after restart still no second effect
        _jreq(base2, f"/agent/orders/{oid}/dispatch", "POST", {}, tok_c2)
        _check("restart_no_redelivery", rx.effect_count.get(action_id) == 1, str(rx.effect_count))

        # temporary failure then success (fresh order, receiver scripted)
        oid2 = "auto_o2"
        _jreq(base2, "/intake", "POST", {"order_id": oid2, "product_id": "client_intake_agent_v1",
                                         "options": {"business_name": "Novum Web Studio"}}, tok_c2)
        _jreq(base2, f"/agent/orders/{oid2}/run", "POST", {"intake": SAMPLE}, tok_c2)
        tok_o2 = _login(base2, "operator", "pw_admin_1")
        _reviewed_approve(base2, "novum", oid2, tok_o2)
        _jreq(base2, "/pay", "POST", {"order_id": oid2, "adapter": "local_marker", "payload": {}}, tok_c2)
        _jreq(base2, f"/agent/orders/{oid2}/finalize", "POST", {}, tok_c2)
        # compute action_id to script the receiver
        st, pk = _jreq(base2, f"/agent/operator/orders/novum/{oid2}/review", token=tok_o2)
        from studio.integrations.action_outbox_v1 import (
            ACTION_TYPE_CLIENT_INTAKE_DELIVERY, compute_action_id,
        )
        aid2 = compute_action_id(order_id=oid2, run_id=pk["run_id"],
                                 contract_sha256=pk["contract_sha256"],
                                 outputs_manifest_sha256=pk["outputs_manifest_sha256"],
                                 action_type=ACTION_TYPE_CLIENT_INTAKE_DELIVERY)
        rx.set_mode(aid2, "temp_then_success")
        st, j = _jreq(base2, f"/agent/orders/{oid2}/dispatch", "POST", {}, tok_c2)
        _check("temp_failure_first_attempt", (j.get("action") or {}).get("status") in ("retry_available", "needs_operator_attention"), str(j)[:150])
        st, od = _jreq(base2, f"/agent/operator/orders/novum/{oid2}/action", token=tok_o2)
        _check("operator_sees_retryable", od.get("state") == "FAILED_RETRYABLE" and od.get("retryable") is True, str(od)[:150])
        st, j = _jreq(base2, f"/agent/operator/orders/novum/{oid2}/retry-action", "POST", {}, tok_o2)
        _check("retry_delivers", st == 200 and j.get("state") == "DELIVERED", str(j)[:150])
        _check("retry_effect_once", rx.effect_count.get(aid2) == 1, str(rx.effect_count))

        # foreign customer cannot read or dispatch
        st, j = _jreq(base2, f"/agent/orders/{oid}/action-status", token=tok_x)
        _check("foreign_read_403", st == 403 and j.get("code") == "forbidden", str(j))
        st, j = _jreq(base2, f"/agent/orders/{oid}/dispatch", "POST", {}, tok_x)
        _check("foreign_dispatch_403", st == 403 and j.get("code") == "forbidden", str(j))

        # bad Origin cannot dispatch or retry
        st, j = _jreq(base2, f"/agent/orders/{oid2}/dispatch", "POST", {}, tok_c2, origin="http://evil.example")
        _check("bad_origin_dispatch_blocked", st == 403 and j.get("code") == "forbidden_origin", str(j))
        st, j = _jreq(base2, f"/agent/operator/orders/novum/{oid2}/retry-action", "POST", {}, tok_o2, origin="http://evil.example")
        _check("bad_origin_retry_blocked", st == 403 and j.get("code") == "forbidden_origin", str(j))

        # no leak of path / token / password / traceback in customer responses
        st, raw = _req(base2, f"/agent/orders/{oid}/action-status", token=tok_c2)
        st, raw2 = _req(base2, f"/agent/orders/{oid}/dispatch", "POST", {}, tok_c2)
        blobs = [raw.decode("utf-8"), raw2.decode("utf-8")] + _ERR_BODIES
        leak_markers = [wd, wd.replace("\\", "/"), wd.replace("\\", "\\\\"), "secret",
                        "Traceback", "pw_customer_1", "pw_admin_1", tok_c2]
        leaks = sorted({m for m in leak_markers for b in blobs if m and m in b})
        _check("no_leak_in_customer_responses", not leaks, str(leaks))

        # final ZIP still verifies and contains customer_outputs/*
        zip_path = os.path.join(wd, "users", "novum", "exports", f"agent_bundle_{oid}.zip")
        ver = verify_agent_delivery_bundle(zip_path)
        with zipfile.ZipFile(zip_path) as z:
            names = z.namelist()
        _check("bundle_verifies", ver.get("ok") is True, str(ver))
        _check("bundle_has_customer_outputs",
               any(n.startswith("customer_outputs/") for n in names)
               and "customer_outputs/scope.md" in names, str([n for n in names if n.startswith("customer_outputs/")]))

        if os.environ.get("AUTOMATION_GATE_BROWSER") == "1":
            _browser_evidence(base2, "novum", "pw_customer_1", "operator", "pw_admin_1", oid)
    finally:
        rx.stop()
        os.environ.pop("AURION_STUDIO_WEBHOOK_URL", None)
        os.environ.pop("AURION_STUDIO_WEBHOOK_SECRET", None)

    failed = [c for c in CHECKS if not c[1]]
    print()
    print(f"checks: {len(CHECKS)}  failed: {len(failed)}")
    if failed:
        for name, _, detail in failed:
            print(f"FAILED: {name} {detail}")
        print("STUDIO_FIRST_WORKING_AUTOMATION_FAIL")
        return 1
    print("STUDIO_FIRST_WORKING_AUTOMATION_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
