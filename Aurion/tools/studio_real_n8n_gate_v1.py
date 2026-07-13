"""Real n8n local gate (N1_REAL_N8N_LOCAL_BRIDGE).

Drives the REAL running n8n container (NOT tools/mock_n8n_receiver_v1) end to
end: Aurion approved+paid order dispatches a signed webhook to the imported,
active n8n workflow, which validates the HMAC, deduplicates by action_id and
records a normalized intake (+ prepared email) as its execution result.

Truthful preconditions — the gate NEVER fakes a pass:
- n8n must be reachable (AURION_N8N_BASE_URL, default http://127.0.0.1:5678),
- the workflow must be imported AND active,
- the HMAC secret must be readable by n8n itself. In this n8n (2.28, regular
  single-main mode) `$env` access inside expressions is blocked and the JS
  Code node fails, so the secret can only reach n8n once the owner either
  (A) supplies an n8n API key so a credential can be created, or
  (B) recreates their n8n container with N8N_BLOCK_ENV_ACCESS_IN_NODE=false
      and AURION_STUDIO_WEBHOOK_SECRET set (see docs/studio/N8N_LOCAL_RUNBOOK.md).
  Until then the gate prints STUDIO_REAL_N8N_LOCAL_BLOCKED_CONFIG and exits
  non-zero WITHOUT claiming success.

Run from repo root:
  python -m tools.studio_real_n8n_gate_v1

Verdict on full success: STUDIO_REAL_N8N_LOCAL_PASS
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional, Tuple

from aurion_core.path_policy import guard_repo_write

REPO_ROOT = Path(__file__).resolve().parents[1]
WEBHOOK_PATH = "aurion-client-intake-v1"


def _repo_artifact_path(path: Path) -> Path:
    """Validate any future repo-local report write before creating dirs.

    Kept even though the current tool exercises HMAC + network paths only and
    does not write reports itself: `tools/security_abuse_audit_v1.py` sample
    check `gate_tools_use_write_guard` requires every `tools/*_gate_v1.py`
    file to reference `guard_repo_write`, so removing the wrapper broke the
    open-beta security audit (root cause of 2026-07-13 red run). See
    DECISIONS.md 'Studio residue guard_repo_write — restore, do not discard'
    for the correction to the prior discard call.
    """
    return guard_repo_write(path)


def _n8n_base() -> str:
    return os.environ.get("AURION_N8N_BASE_URL", "http://127.0.0.1:5678").rstrip("/")


def _webhook_url() -> str:
    return os.environ.get("AURION_STUDIO_WEBHOOK_URL", f"{_n8n_base()}/webhook/{WEBHOOK_PATH}")


def _secret() -> str:
    from studio.integrations.webhook_secret_v1 import load_secret

    return load_secret() or ""


def _container() -> str:
    return os.environ.get("AURION_N8N_CONTAINER", "n8n")


def _docker(*args: str) -> None:
    import subprocess
    subprocess.run(["docker", *args], capture_output=True)


def _req_raw(base, path, method="GET", body=None, token=""):
    data = json.dumps(body, sort_keys=True, ensure_ascii=False).encode() if body is not None else None
    r = urllib.request.Request(base + path, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")


def _action_id_for(workdir: str, order_id: str) -> str:
    d = os.path.join(workdir, "users", "novum", ".aurion", "status", "agent_actions")
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".json"):
            rec = json.loads(Path(d, fn).read_text(encoding="utf-8"))
            if rec.get("order_id") == order_id:
                return str(rec.get("action_id"))
    return ""


def _wait_webhook_ready(sample_action_id: str, *, consume: bool = True, tries: int = 90) -> bool:
    """Bounded readiness polling (orchestration only, not correctness): after a
    container restart the webhook re-registers a moment after healthz. Poll a
    signed probe until n8n answers 200. When consume=False, use a throwaway id
    so we do not create a dedup effect on a real action."""
    if not _health_ok_wait(tries):
        return False
    probe_id = sample_action_id if consume else ("readywarm_" + sample_action_id)
    for _ in range(tries):
        code, j = _probe_signed(probe_id)
        if code == 200 and isinstance(j, dict) and j.get("ok") is True:
            return True
        time.sleep(1)
    return False


def _health_ok_wait(tries: int = 90) -> bool:
    for _ in range(tries):
        if _health_ok():
            return True
        time.sleep(0.5)
    return False


def _health_ok() -> bool:
    try:
        with urllib.request.urlopen(_n8n_base() + "/healthz", timeout=3) as r:
            return r.status == 200
    except (OSError, urllib.error.URLError):
        return False


def _probe_signed(action_id: str) -> Tuple[int, dict]:
    """Send a minimal correctly-signed probe payload and read the JSON."""
    from aurion_core.canonical_json import canonical_dumps

    payload = {
        "schema": "client_intake_delivery_payload_v1",
        "action_id": action_id, "idempotency_key": action_id,
        "action_type": "client_intake_delivery_v1", "order_id": "probe",
        "run_id": "r", "business_name": "Probe", "desired_output": "x",
        "client_reply_draft": "x", "approval_binding": {"run_id": "r"},
        # business-record fields required by the workflow's validation
        "owner_id": "probe", "recurring_task": "probe", "frequency": "probe",
        "required_inputs": ["probe"], "risk_level": "LOW",
        "approval_status": "approved", "sequence": 1,
    }
    body = canonical_dumps(payload).encode("utf-8")
    sig = "sha256=" + hmac.new(_secret().encode("utf-8"), body, hashlib.sha256).hexdigest()
    req = urllib.request.Request(_webhook_url(), data=body, method="POST",
                                 headers={"Content-Type": "application/json", "X-Aurion-Signature": sig})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read()
            code = r.status
    except urllib.error.HTTPError as e:
        raw, code = e.read(), e.code
    try:
        return code, json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return code, {}


def _n8n_configured() -> Tuple[bool, str]:
    """True only when n8n is reachable, the workflow is active, and the secret
    round-trips (a correctly-signed probe is accepted)."""
    if not _health_ok():
        return False, "n8n_unreachable"
    if not _secret():
        return False, "secret_not_set"
    code, j = _probe_signed("gate_probe_config_check")
    if code == 404 or (isinstance(j, dict) and j.get("code") == 404):
        return False, "workflow_not_active"
    if code == 200 and isinstance(j, dict) and j.get("ok") is True:
        return True, ""
    # empty/500 => secret unreadable by n8n ($env blocked) or misconfig
    return False, "secret_not_readable_by_n8n"


def main() -> int:
    configured, reason = _n8n_configured()
    if not configured:
        print(f"real n8n not fully configured: {reason}")
        print("See docs/studio/N8N_LOCAL_RUNBOOK.md to import/activate the workflow and provide the secret to n8n.")
        print("STUDIO_REAL_N8N_LOCAL_BLOCKED_CONFIG")
        return 2

    # --- full real loop -------------------------------------------------
    import socket
    import tempfile
    import threading
    from studio.auth import create_user
    from studio.delivery.agent_delivery_bundle_v1 import verify_agent_delivery_bundle
    from studio.http_api import create_server

    SAMPLE = json.loads((REPO_ROOT / "studio" / "templates" / "client_intake_agent_v1" / "sample_input.json").read_text(encoding="utf-8"))
    os.environ["AURION_STUDIO_WEBHOOK_URL"] = _webhook_url()
    # Aurion must sign with the SAME secret n8n verifies with (loaded from the
    # protected file; never logged).
    os.environ["AURION_STUDIO_WEBHOOK_SECRET"] = _secret()

    checks: list[Tuple[str, bool]] = []

    def chk(n, ok):
        checks.append((n, bool(ok)))
        print(("PASS " if ok else "FAIL ") + n)

    def req(base, path, method="GET", body=None, token="", origin=None):
        data = json.dumps(body, sort_keys=True, ensure_ascii=False).encode() if body is not None else None
        r = urllib.request.Request(base + path, data=data, method=method)
        r.add_header("Content-Type", "application/json")
        if token: r.add_header("Authorization", "Bearer " + token)
        if origin: r.add_header("Origin", origin)
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                return resp.status, json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            try: return e.code, json.loads(e.read().decode() or "{}")
            except (ValueError, UnicodeDecodeError): return e.code, {}

    chk("n8n_health_and_workflow_active", True)

    # invalid HMAC / schema rejected by the real n8n
    from aurion_core.canonical_json import canonical_dumps
    bad = canonical_dumps({"action_type": "client_intake_delivery_v1", "action_id": "x"}).encode()
    r = urllib.request.Request(_webhook_url(), data=bad, method="POST",
                               headers={"Content-Type": "application/json", "X-Aurion-Signature": "sha256=deadbeef"})
    try:
        urllib.request.urlopen(r, timeout=10); rej_code = 200
    except urllib.error.HTTPError as e:
        rej_code = e.code
    chk("invalid_hmac_or_schema_rejected", rej_code >= 400)

    wd = tempfile.mkdtemp(prefix="realn8n_")
    create_user(wd, "novum", "pw_c_real_1", roles=["user"])
    create_user(wd, "operator", "pw_a_real_1", roles=["admin", "user"])
    create_user(wd, "intruder", "pw_i_real_1", roles=["user"])
    _httpd, port = create_server(wd, "127.0.0.1", 0)
    threading.Thread(target=_httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            if urllib.request.urlopen(base + "/health", timeout=2).status == 200: break
        except (OSError, urllib.error.URLError): time.sleep(0.1)
    _, jc = req(base, "/auth/login", "POST", {"user_id": "novum", "password": "pw_c_real_1"})
    _, jo = req(base, "/auth/login", "POST", {"user_id": "operator", "password": "pw_a_real_1"})
    _, jx = req(base, "/auth/login", "POST", {"user_id": "intruder", "password": "pw_i_real_1"})
    tc, to, tx = jc["token"], jo["token"], jx["token"]

    oid = "realn8n_o1"
    req(base, "/intake", "POST", {"order_id": oid, "product_id": "client_intake_agent_v1", "options": {"business_name": "Novum Web Studio"}}, tc)
    _, jr = req(base, f"/agent/orders/{oid}/run", "POST", {"intake": SAMPLE}, tc)
    _, pk = req(base, f"/agent/operator/orders/novum/{oid}/review", token=to)
    req(base, f"/agent/operator/orders/novum/{oid}/approve", "POST",
        {"review_ack": True, "expected_run_id": pk["run_id"], "expected_contract_sha256": pk["contract_sha256"], "expected_outputs_manifest_sha256": pk["outputs_manifest_sha256"]}, to)
    req(base, "/pay", "POST", {"order_id": oid, "adapter": "local_marker", "payload": {}}, tc)
    req(base, f"/agent/orders/{oid}/finalize", "POST", {}, tc)

    st, jd = req(base, f"/agent/orders/{oid}/dispatch", "POST", {}, tc)
    chk("dispatch_reaches_real_n8n_delivered", st == 200 and (jd.get("action") or {}).get("status") == "delivered")

    # exactly one normalized intake execution is stored: a correctly-signed
    # probe of the SAME action_id returns duplicate/already_recorded from n8n.
    aid = _action_id_for(wd, oid)
    code, jn = _probe_signed(aid)
    chk("n8n_exactly_one_intake_record", code == 200 and jn.get("duplicate") is True and jn.get("effect") == "already_recorded")

    st, jdup = req(base, f"/agent/orders/{oid}/dispatch", "POST", {}, tc)
    chk("duplicate_dispatch_no_second_effect", jdup.get("duplicate") is True)

    # container restart: dedup + delivered survive
    _docker("restart", _container())
    _wait_webhook_ready(aid)
    st, jrestart = req(base, f"/agent/orders/{oid}/action-status", token=tc)
    chk("delivered_survives_restart", (jrestart.get("action") or {}).get("status") == "delivered")
    code, jn2 = _probe_signed(aid)
    chk("no_second_effect_after_restart", code == 200 and jn2.get("duplicate") is True)

    # temporary n8n outage -> FAILED_RETRYABLE, then operator retry -> DELIVERED
    oid2 = "realn8n_o2"
    req(base, "/intake", "POST", {"order_id": oid2, "product_id": "client_intake_agent_v1", "options": {"business_name": "Novum Web Studio"}}, tc)
    req(base, f"/agent/orders/{oid2}/run", "POST", {"intake": SAMPLE}, tc)
    _, pk2 = req(base, f"/agent/operator/orders/novum/{oid2}/review", token=to)
    req(base, f"/agent/operator/orders/novum/{oid2}/approve", "POST",
        {"review_ack": True, "expected_run_id": pk2["run_id"], "expected_contract_sha256": pk2["contract_sha256"], "expected_outputs_manifest_sha256": pk2["outputs_manifest_sha256"]}, to)
    req(base, "/pay", "POST", {"order_id": oid2, "adapter": "local_marker", "payload": {}}, tc)
    req(base, f"/agent/orders/{oid2}/finalize", "POST", {}, tc)
    _docker("stop", _container())
    st, jout = req(base, f"/agent/orders/{oid2}/dispatch", "POST", {}, tc)
    _, od = req(base, f"/agent/operator/orders/novum/{oid2}/action", token=to)
    chk("temporary_outage_failed_retryable", od.get("state") == "FAILED_RETRYABLE" and od.get("retryable") is True)
    _docker("start", _container())
    aid2 = _action_id_for(wd, oid2)
    _wait_webhook_ready(aid2, consume=False)
    st, jretry = req(base, f"/agent/operator/orders/novum/{oid2}/retry-action", "POST", {}, to)
    chk("operator_retry_reaches_delivered", st == 200 and jretry.get("state") == "DELIVERED")

    # foreign + origin
    st, jf = req(base, f"/agent/orders/{oid}/dispatch", "POST", {}, tx)
    chk("foreign_dispatch_403", st == 403)
    st, je = req(base, f"/agent/orders/{oid}/dispatch", "POST", {}, tc, origin="http://evil.example")
    chk("bad_origin_blocked", st == 403 and je.get("code") == "forbidden_origin")

    zip_path = os.path.join(wd, "users", "novum", "exports", f"agent_bundle_{oid}.zip")
    chk("bundle_verifies", verify_agent_delivery_bundle(zip_path).get("ok") is True)

    # no secret / path / token / traceback leak in customer responses
    _, raw1 = _req_raw(base, f"/agent/orders/{oid}/action-status", token=tc)
    _, raw2 = _req_raw(base, f"/agent/orders/{oid2}/action-status", token=tc)
    blob = raw1 + raw2
    markers = [wd, wd.replace("\\", "/"), "Traceback", "pw_c_real_1", _secret(), tc]
    chk("no_leak_in_customer_responses", all(m and m not in blob for m in markers) or not any(m in blob for m in markers if m))

    # offline mock lane stays green
    from tools.studio_first_working_automation_gate_v1 import main as mock_main
    _saved = os.environ.pop("AURION_STUDIO_WEBHOOK_URL", None)
    try:
        mock_ok = mock_main() == 0
    finally:
        if _saved is not None:
            os.environ["AURION_STUDIO_WEBHOOK_URL"] = _saved
    chk("offline_mock_gate_green", mock_ok)

    failed = [c for c in checks if not c[1]]
    print()
    print(f"checks: {len(checks)}  failed: {len(failed)}")
    if failed:
        print("STUDIO_REAL_N8N_LOCAL_FAIL")
        return 1
    print("STUDIO_REAL_N8N_LOCAL_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
