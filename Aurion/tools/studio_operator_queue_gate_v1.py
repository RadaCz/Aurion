"""Studio Operator Approval Queue browser gate (A2).

Real auth-enabled studio.http_api server + Playwright:
admin logs into studio/ui/operator.html, sees pending orders of two
customers (PASS + ESCALATED) and one already-approved order, filters the
queue, opens the detail (risk + binding hashes), approves customer A's run
with a normal click, watches the counts move, while a customer login gets no
operator access (API 403 + UI refusal). Also checks the three viewports for
overflow, console/page errors and leak-free DOM (no raw intake, no
filesystem paths, no exception text).

Run from repo root:
  python -m tools.studio_operator_queue_gate_v1

Screenshots: reports/operator_queue_ui/
Verdict on success: STUDIO_OPERATOR_REVIEW_PASS
(the legacy STUDIO_OPERATOR_APPROVAL_QUEUE_PASS line is kept for compatibility)
"""

from __future__ import annotations

import json
import re
import socket
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional, Tuple

from aurion_core.path_policy import guard_repo_write

REPO_ROOT = Path(__file__).resolve().parents[1]
SHOTS = REPO_ROOT / "reports" / "operator_queue_ui"

CHECKS: list[Tuple[str, bool, str]] = []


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


def _req(base: str, path: str, method: str = "GET", body: Optional[dict] = None, token: str = ""):
    data = json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8") if body is not None else None
    r = urllib.request.Request(base + path, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return int(resp.status), resp.read()
    except urllib.error.HTTPError as e:
        return int(e.code), e.read()


def _jreq(base, path, method="GET", body=None, token=""):
    st, raw = _req(base, path, method, body, token)
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        obj = {}
    return st, obj if isinstance(obj, dict) else {}


def _seed(base: str) -> dict:
    """Production-path seed: three customers + one non-agent order."""
    sample = json.loads(
        (REPO_ROOT / "studio" / "templates" / "client_intake_agent_v1" / "sample_input.json")
        .read_text(encoding="utf-8")
    )
    toks = {}
    for u, p in (("admin", "pw_admin"), ("cust_a", "pw_a"), ("cust_b", "pw_b"), ("cust_c", "pw_c")):
        st, j = _jreq(base, "/auth/login", "POST", {"user_id": u, "password": p})
        assert st == 200, (u, j)
        toks[u] = j["token"]

    def order(owner, oid, intake):
        st, j = _jreq(base, "/intake", "POST",
                      {"order_id": oid, "product_id": "client_intake_agent_v1",
                       "options": {"business_name": owner}}, toks[owner])
        assert st == 200 and j.get("status") == "ok", j
        st, j = _jreq(base, f"/agent/orders/{oid}/run", "POST", {"intake": intake}, toks[owner])
        return j

    j = order("cust_a", "ord_a", sample)
    assert j.get("verdict") == "AGENT_RUN_PASS", j
    amb = dict(sample)
    amb["desired_output"] = "anything"
    j = order("cust_b", "ord_b", amb)
    assert j.get("verdict") == "AGENT_RUN_ESCALATED", j
    j = order("cust_c", "ord_c", sample)
    assert j.get("verdict") == "AGENT_RUN_PASS", j
    # A2.2 reviewed approval: load the packet, approve with its exact binding.
    st, packet = _jreq(base, "/agent/operator/orders/cust_c/ord_c/review", token=toks["admin"])
    assert st == 200, packet
    st, j = _jreq(base, "/agent/operator/orders/cust_c/ord_c/approve", "POST", {
        "review_ack": True,
        "expected_run_id": packet["run_id"],
        "expected_contract_sha256": packet["contract_sha256"],
        "expected_outputs_manifest_sha256": packet["outputs_manifest_sha256"],
    }, toks["admin"])
    assert st == 200 and j.get("approved") is True, j

    st, j = _jreq(base, "/intake", "POST",
                  {"order_id": "plain_cli", "template_id": "python_cli",
                   "options": {"tool_name": "t", "entrypoint": "t"}}, toks["cust_a"])
    assert st == 200, j
    return {"toks": toks, "sample": sample}


def main() -> int:
    CHECKS.clear()
    from playwright.sync_api import sync_playwright

    from studio.auth import create_user
    from studio.http_api import serve

    guard_repo_write(SHOTS)
    SHOTS.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as wd:
        create_user(wd, "admin", "pw_admin", roles=["admin", "user"])
        for c in ("a", "b", "c"):
            create_user(wd, f"cust_{c}", f"pw_{c}", roles=["user"])
        port = _free_port()
        threading.Thread(target=serve, args=(wd, "127.0.0.1", port), daemon=True).start()
        base = f"http://127.0.0.1:{port}"
        for _ in range(50):
            try:
                if _req(base, "/health")[0] == 200:
                    break
            except (OSError, urllib.error.URLError):
                pass
            time.sleep(0.1)

        seeded = _seed(base)
        toks = seeded["toks"]
        sample = seeded["sample"]

        # API-side authorization proof (mirrors the UI expectations).
        st, _ = _req(base, "/agent/operator/approval-queue", token=toks["cust_a"])
        _check("api_customer_403", st == 403)
        st, _ = _req(base, "/agent/operator/approval-queue")
        _check("api_anonymous_401", st == 401)

        page_errors: list[str] = []
        console_errors: list[str] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.on("console", lambda m: console_errors.append(str(m.text)) if m.type == "error" else None)

            def _strip_studio_prefix(route):
                url = route.request.url
                new = re.sub(r"^(http://127\.0\.0\.1:\d+)/studio(?=/|$)", r"\1", url, count=1)
                route.continue_(url=new)

            page.route("**/studio/**", _strip_studio_prefix)

            # 1) admin login
            page.goto(f"{base}/ui/operator.html")
            page.fill("#login_user", "admin")
            page.fill("#login_pass", "pw_admin")
            page.click("#login_btn")
            page.wait_for_selector("#queue_card", state="visible", timeout=15000)
            _check("admin_login_opens_queue", True)

            # 2) counts: pending 2 (a PASS + b ESCALATED), escalated 1, approved 1
            page.wait_for_function(
                "() => document.getElementById('stat_pending').textContent === '2'", timeout=15000
            )
            counts = {
                k: page.locator(f"#stat_{k}").inner_text()
                for k in ("pending", "escalated", "approved", "blocked")
            }
            _check(
                "queue_counts",
                counts == {"pending": "2", "escalated": "1", "approved": "1", "blocked": "0"},
                str(counts),
            )
            rows = page.locator("#queue_rows .qrow")
            _check("pending_filter_shows_two_rows", rows.count() == 2, str(rows.count()))
            body_text = page.inner_text("body")
            _check("non_agent_order_absent", "plain_cli" not in body_text)

            # 3) filters
            page.click(".filters button[data-filter='escalated']")
            _check("filter_escalated_one_row", page.locator("#queue_rows .qrow").count() == 1)
            page.click(".filters button[data-filter='approved']")
            _check("filter_approved_one_row", page.locator("#queue_rows .qrow").count() == 1)
            page.click(".filters button[data-filter='all']")
            _check("filter_all_three_rows", page.locator("#queue_rows .qrow").count() == 3)
            page.click(".filters button[data-filter='pending']")

            page.screenshot(path=str(SHOTS / "desktop_queue_overview.png"), full_page=True)

            # 4) open detail for cust_a/ord_a — review packet actually visible
            page.locator("#queue_rows .qrow", has_text="ord_a").first.click()
            page.wait_for_selector("#drawer", state="visible", timeout=10000)
            page.wait_for_function(
                "() => document.getElementById('review_sections').childElementCount >= 5",
                timeout=15000,
            )
            drawer_text = page.inner_text("#drawer")
            _check("detail_shows_risk", "MEDIUM" in drawer_text, drawer_text[:120])
            _check("detail_shows_binding_hashes", len(re.findall(r"\b[0-9a-f]{64}\b", drawer_text)) >= 2)
            _check("detail_title_owner_order", "cust_a / ord_a" in drawer_text)
            # scope is expanded by default; the operator expands the reply and
            # limitations sections like a human reviewer would
            _check("scope_visible_by_default", "Scope Draft" in drawer_text, drawer_text[:200])
            page.locator("#review_sections summary", has_text="Proposed client reply").click()
            page.locator("#review_sections summary", has_text="Limitations").click()
            drawer_text = page.inner_text("#drawer")
            _check(
                "review_packet_visible",
                "Client Reply Draft" in drawer_text and "Never sends email" in drawer_text,
                drawer_text[:200],
            )
            # exactly one dominant primary action
            _check("single_primary_action", page.locator("#drawer .btn-primary").count() == 1)
            page.screenshot(path=str(SHOTS / "desktop_detail.png"), full_page=True)

            # 5) Approve is gated on the explicit review acknowledgement
            approve = page.locator("#approve_btn")
            _check("approve_disabled_without_ack", approve.is_disabled())
            page.check("#review_ack")
            _check("approve_enabled_after_ack", approve.is_enabled())

            # 5b) stale simulation: outputs change AFTER the packet was loaded
            scope_p = Path(wd, "users", "cust_a", "agent", "ord_a", "outputs", "scope.md")
            original_scope = scope_p.read_bytes()
            scope_p.write_bytes(original_scope + b"\nconcurrent change\n")
            approve.click()  # normal click, no force
            page.wait_for_function(
                "() => document.getElementById('drawer_hint').textContent.includes('changed while you were reviewing')",
                timeout=15000,
            )
            _check("stale_shows_human_warning", True)
            _check("stale_keeps_approve_closed", approve.is_disabled())
            _check("stale_did_not_approve", page.locator("#stat_pending").inner_text() == "2")
            scope_p.write_bytes(original_scope)

            # 5c) fresh packet after refresh approves cleanly
            page.click("#close_btn")
            page.locator("#queue_rows .qrow", has_text="ord_a").first.click()
            page.wait_for_function(
                "() => document.getElementById('review_sections').childElementCount >= 5",
                timeout=15000,
            )
            page.check("#review_ack")
            page.click("#approve_btn")
            page.wait_for_function(
                "() => document.getElementById('drawer_hint').textContent.includes('Approved run')",
                timeout=15000,
            )
            _check("approved_confirms_run_id", re.search(r"Approved run [0-9a-f]{16}", page.inner_text("#drawer_hint")) is not None)
            page.click("#close_btn")

            # 6) queue updates: pending down, approved up
            page.wait_for_function(
                "() => document.getElementById('stat_pending').textContent === '1'", timeout=15000
            )
            _check("pending_dropped", page.locator("#stat_pending").inner_text() == "1")
            _check("approved_rose", page.locator("#stat_approved").inner_text() == "2")
            page.screenshot(path=str(SHOTS / "desktop_approved_outcome.png"), full_page=True)

            # server truth: approval bound to the exact latest run
            st, d = _jreq(base, "/agent/operator/orders/cust_a/ord_a/status", token=toks["admin"])
            binding_ok = (
                st == 200
                and d["binding"]["approval"]["run_id"] == d["binding"]["current"]["run_id"]
                and d["binding"]["approval"]["approved_by"] == "admin"
            )
            _check("approval_bound_to_latest_run", binding_ok, str(d.get("binding"))[:160])

            # 7) leak-free DOM — check the VISIBLE text (page.content() would
            # match the UI's own label-map constants inside <script>)
            dom = page.inner_text("body")
            leaks = [
                w for w in (
                    sample["recurring_task"], sample["escalation_contact"],
                    "Traceback", wd.replace("\\", "/"), wd.replace("\\", "\\\\"),
                    "AGENT_RUN_PASS",  # raw internal code must be mapped to a label
                )
                if w in dom
            ]
            _check("dom_leak_free", not leaks, str(leaks))

            # 8) viewports: no horizontal overflow, queue + drawer usable
            for w, h, name in ((1280, 800, "desktop"), (390, 844, "mobile_390x844"), (360, 800, "mobile_360x800")):
                page.set_viewport_size({"width": w, "height": h})
                page.wait_for_timeout(150)
                overflow = page.evaluate(
                    "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
                )
                _check(f"no_overflow_{name}", overflow <= 2, f"{overflow}px")
                if name != "desktop":
                    page.locator("#queue_rows .qrow").first.click()
                    page.wait_for_selector("#drawer", state="visible", timeout=10000)
                    # Approve CTA must sit inside the viewport (not overlapping off-screen)
                    box = page.locator("#approve_btn").bounding_box()
                    _check(
                        f"cta_visible_{name}",
                        box is not None and box["y"] + box["height"] <= h and box["x"] >= 0,
                        str(box),
                    )
                    page.screenshot(path=str(SHOTS / f"{name}_detail.png"), full_page=False)
                    page.click("#close_btn")
                    page.screenshot(path=str(SHOTS / f"{name}_queue.png"), full_page=True)

            # 9) customer login gets no operator access in the UI
            page.set_viewport_size({"width": 1280, "height": 800})
            page.evaluate("() => sessionStorage.clear()")
            page.goto(f"{base}/ui/operator.html")
            page.fill("#login_user", "cust_a")
            page.fill("#login_pass", "pw_a")
            page.click("#login_btn")
            page.wait_for_function(
                "() => document.getElementById('auth_state').textContent.includes('no operator')",
                timeout=15000,
            )
            _check("customer_ui_refused", not page.locator("#queue_card").is_visible())

            browser.close()

        _check("no_page_errors", not page_errors, str(page_errors[:2]))
        # The customer-refusal step intentionally receives a 403 and the
        # stale-approval simulation intentionally receives a 409 (the browser
        # logs every non-2xx fetch as a resource error); anything else fails.
        unexpected_console = [
            m for m in console_errors
            if "status of 403" not in m and "status of 401" not in m and "status of 409" not in m
        ]
        _check("no_unexpected_console_errors", not unexpected_console, str(unexpected_console[:2]))

    # The review-flow checks (packet visibility, ack gating, stale simulation,
    # approved run id) must all be present and passing before we emit the
    # review verdict — so the verdict truthfully proves A2.2, not just the
    # earlier approval-queue behaviour.
    review_checks = {
        "review_packet_visible", "approve_disabled_without_ack",
        "approve_enabled_after_ack", "stale_shows_human_warning",
        "stale_keeps_approve_closed", "stale_did_not_approve",
        "approved_confirms_run_id",
    }
    present = {c[0] for c in CHECKS}
    review_ok = review_checks <= present and all(c[1] for c in CHECKS if c[0] in review_checks)

    failed = [c for c in CHECKS if not c[1]]
    print()
    print(f"checks: {len(CHECKS)}  failed: {len(failed)}")
    if failed or not review_ok:
        for name, _, detail in failed:
            print(f"FAILED: {name} {detail}")
        if not review_ok:
            print("FAILED: review_flow_checks_missing "
                  + str(sorted(review_checks - {c[0] for c in CHECKS if c[1]})))
        print("STUDIO_OPERATOR_REVIEW_FAIL")
        print("STUDIO_OPERATOR_APPROVAL_QUEUE_FAIL")
        return 1
    # Primary A2.2 verdict; the legacy queue verdict is kept for compatibility.
    print("STUDIO_OPERATOR_REVIEW_PASS")
    print("STUDIO_OPERATOR_APPROVAL_QUEUE_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
