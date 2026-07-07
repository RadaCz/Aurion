"""Customer UI checks for the Client Intake Agent panel (AGENT_SERVICE_MVP).

Static safety checks + real-browser (Playwright) flow at desktop 1280x800,
mobile 390x844 and 360x800. Screenshots land in reports/agent_service_ui/.
"""

from __future__ import annotations

import json
import re
import socket
import tempfile
import threading
from pathlib import Path

import pytest

from studio.http_api import serve
from tests._helpers.http_client import http_json_url

pytestmark = [pytest.mark.studio]

REPO_ROOT = Path(__file__).resolve().parents[1]
UI_FILE = REPO_ROOT / "studio" / "ui" / "customer.html"
SAMPLE = json.loads(
    (REPO_ROOT / "studio" / "templates" / "client_intake_agent_v1" / "sample_input.json").read_text(encoding="utf-8")
)


def _agent_markup(html: str) -> str:
    # The agent card markup: from its comment marker to the Response card.
    start = html.index("Client Intake Agent panel")
    end = html.index('<pre id="out">')
    return html[start:end]


def _agent_script(html: str) -> str:
    # The agent JS block: from its marker comment to the end of the script.
    start = html.index("Agent service (AGENT_SERVICE_MVP): Client Intake Agent panel.")
    end = html.index("</script>", start)
    return html[start:end]


def test_agent_panel_static_safety():
    html = UI_FILE.read_text(encoding="utf-8")
    sec = _agent_markup(html) + _agent_script(html)

    # Required UI elements exist.
    for el_id in (
        "agent_card", "agent_run", "agent_refresh", "agent_download",
        "agent_does", "agent_does_not", "agent_escalation", "agent_questions",
        "agent_setup_steps", "agent_order_stage", "agent_phase", "agent_verdict",
        "agent_monitoring", "agent_risk_pill", "agent_ai_pill", "agent_approval_pill",
    ):
        assert f'id="{el_id}"' in html, f"missing #{el_id}"

    # Download is disabled by default (before approval/delivery ready).
    assert re.search(r'id="agent_download"[^>]*\bdisabled\b', html)

    # No inline event handlers in the agent section (no onclick= etc. with data).
    assert not re.search(r"\son(click|load|error|submit|change)\s*=", sec, re.IGNORECASE)

    # Server data rendered via textContent only — the agent JS never assigns
    # innerHTML from dynamic values.
    assert ".innerHTML" not in sec
    assert "textContent" in sec

    # Honest copy: no autonomous/approval-faking claims; approval is explicit.
    assert "human review" in sec.lower()
    # One primary action in the agent card markup (Run agent).
    assert sec.count('class="btn primary"') == 1


def test_public_catalog_routes_agent_to_structured_customer_flow():
    catalog = (REPO_ROOT / "studio" / "ui" / "index.html").read_text(encoding="utf-8")
    customer = UI_FILE.read_text(encoding="utf-8")
    assert 'tid === "client_intake_agent"' in catalog
    assert '"./customer.html?template_id="' in catalog
    assert 'b1.textContent = "Configure agent"' in catalog
    assert 'new URLSearchParams(location.search).get("template_id")' in customer
    assert 'a.href = studioURL(`/orders/${encodeURIComponent(orderId)}/download' in catalog
    assert 'a.href = studioURL(`/orders/${encodeURIComponent(orderId)}/download' in customer


def _free_port() -> int:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()


def _wait(base: str) -> bool:
    try:
        status, _, _ = http_json_url(
            base + "/health", "GET", timeout_seconds=2, max_attempts=50
        )
        return status == 200
    except AssertionError:
        return False


def test_customer_ui_browser_three_viewports():
    playwright = pytest.importorskip("playwright.sync_api")
    # importorskip only checks the package; the browser binary may still be absent.
    from tests._helpers.browser_probe import chromium_ready
    _ready, _reason = chromium_ready()
    if not _ready:
        pytest.skip(_reason)

    shots = REPO_ROOT / "reports" / "agent_service_ui"
    shots.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as wd:
        port = _free_port()
        threading.Thread(target=serve, args=(wd, "127.0.0.1", port), daemon=True).start()
        base = f"http://127.0.0.1:{port}"
        assert _wait(base)

        page_errors: list[str] = []
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            # The UI adds a '/studio' prefix when it is not served on port 8080
            # (production runs behind the portal proxy). Strip it here so the
            # test talks to the same standalone server the customer would.
            def _strip_studio_prefix(route):
                url = route.request.url
                new = re.sub(r"^(http://127\.0\.0\.1:\d+)/studio(?=/|$)", r"\1", url, count=1)
                route.continue_(url=new)

            page.route("**/studio/**", _strip_studio_prefix)

            page.goto(f"{base}/ui/customer.html?template_id=client_intake_agent")
            page.wait_for_selector("#template option", state="attached", timeout=15000)

            # Public catalog deep-link selects the agent and opens its structured intake.
            page.wait_for_selector("#agent_card", state="visible", timeout=10000)
            assert page.locator("#template").input_value() == "client_intake_agent"
            assert page.locator("#agent_intake_fields input").count() == 11

            # Static facts are rendered; download starts disabled.
            assert page.locator("#agent_download").is_disabled()
            assert "MEDIUM" in page.locator("#agent_risk_pill").inner_text()

            # Create the order through the real top form.
            page.fill("#opt_business_name", "Browser Co")
            page.fill("#order_id", "ui_browser_order")
            page.click("#submit")
            page.wait_for_function(
                "() => document.getElementById('out').textContent.includes('ui_browser_order')",
                timeout=30000,
            )

            # Fill the structured intake and run the agent.
            for key, label in [
                ("recurring_task", SAMPLE["recurring_task"]),
                ("frequency", SAMPLE["frequency"]),
                ("current_time_cost", SAMPLE["current_time_cost"]),
                ("tools_and_sources", ", ".join(SAMPLE["tools_and_sources"])),
                ("required_inputs", ", ".join(SAMPLE["required_inputs"])),
                ("desired_output", SAMPLE["desired_output"]),
                ("worst_failure", SAMPLE["worst_failure"]),
                ("human_approval_points", ", ".join(SAMPLE["human_approval_points"])),
                ("success_definition", SAMPLE["success_definition"]),
                ("failure_definition", SAMPLE["failure_definition"]),
                ("escalation_contact", SAMPLE["escalation_contact"]),
            ]:
                page.fill(f"#agent_in_{key}", label)
            page.click("#agent_run")
            page.wait_for_function(
                "() => document.getElementById('agent_verdict').textContent === 'AGENT_RUN_PASS'",
                timeout=30000,
            )

            # A browser refresh must restore the active order and its server status.
            page.reload()
            page.wait_for_function(
                "() => document.getElementById('agent_verdict').textContent === 'AGENT_RUN_PASS'",
                timeout=30000,
            )
            assert page.locator("#order_id").input_value() == "ui_browser_order"

            # Approval pending -> download must remain disabled.
            assert page.locator("#agent_download").is_disabled()
            assert "pending" in page.locator("#agent_approval_pill").inner_text().lower()

            page.screenshot(path=str(shots / "desktop_1280x800.png"), full_page=True)

            for w, h, name in ((390, 844, "mobile_390x844"), (360, 800, "mobile_360x800")):
                page.set_viewport_size({"width": w, "height": h})
                page.wait_for_timeout(200)
                assert page.locator("#agent_card").is_visible()
                assert page.locator("#agent_run").is_visible()
                # No horizontal overflow beyond a small tolerance.
                overflow = page.evaluate(
                    "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
                )
                assert overflow <= 2, f"horizontal overflow {overflow}px at {name}"
                page.screenshot(path=str(shots / f"{name}.png"), full_page=True)

            browser.close()

        assert not page_errors, page_errors
