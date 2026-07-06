"""Business-loop contract tests (STUDIO_N8N_BUSINESS_LOOP).

Three kinds of checks:
1. Offline/static: the versioned workflow stores the business record and the
   email-draft artifact in the dedicated persistent volume, validates all
   business fields, and never embeds a secret.
2. Offline/unit: Aurion's connector-result handling is fail-closed — foreign
   action_ids are rejected, values are sanitized to identifier tokens, the
   stored outcome settles exactly once with DELIVERED, and the human labels
   never expose raw internals.
3. Live: when the real n8n is fully configured, the standalone business-loop
   gate must PASS; otherwise the live test SKIPS with the exact reason.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.studio]

REPO_ROOT = Path(__file__).resolve().parents[1]
WF = REPO_ROOT / "deploy" / "n8n" / "workflows" / "aurion_client_intake_delivery_v1.json"


# --- 1. static workflow contract -------------------------------------------

def test_workflow_writes_business_record_and_draft_to_persistent_volume():
    wf = json.loads(WF.read_text(encoding="utf-8"))
    writes = [n for n in wf["nodes"] if n["type"] == "n8n-nodes-base.readWriteFile"]
    assert len(writes) == 2
    files = sorted(str(n["parameters"]["fileName"]) for n in writes)
    assert files[0].startswith("=/aurion-data/drafts/")
    assert files[1].startswith("=/aurion-data/records/")
    for n in writes:
        assert n["parameters"]["operation"] == "write"
    # both writes happen on the DEDUPED (kept) branch only
    conns = wf["connections"]
    kept = conns["Dedup by action_id"]["main"][0][0]["node"]
    assert kept == "Record to file"


def test_workflow_validates_business_fields_and_approval():
    wf = json.loads(WF.read_text(encoding="utf-8"))
    if_node = next(n for n in wf["nodes"] if n["type"] == "n8n-nodes-base.if")
    blob = json.dumps(if_node)
    for field in ("owner_id", "recurring_task", "frequency", "risk_level",
                  "sequence"):
        assert field in blob, field
    assert "approval_status === 'approved'" in blob


def test_workflow_draft_is_artifact_never_a_send():
    blob = WF.read_text(encoding="utf-8")
    assert "REPLACE_WITH_CLIENT_EMAIL_BEFORE_SENDING" in blob
    assert "human_must_review_and_send_manually" in blob
    assert "artifact_pending_gmail_oauth" in blob
    # no Gmail/SMTP send node while OAuth is not connected
    wf = json.loads(WF.read_text(encoding="utf-8"))
    types = {n["type"] for n in wf["nodes"]}
    assert "n8n-nodes-base.gmail" not in types
    assert "n8n-nodes-base.emailSend" not in types


def test_workflow_responses_are_stable_and_secret_free():
    wf = json.loads(WF.read_text(encoding="utf-8"))
    responders = {n["name"]: n for n in wf["nodes"]
                  if n["type"] == "n8n-nodes-base.respondToWebhook"}
    assert set(responders) == {"Respond created", "Respond duplicate", "Respond rejected"}
    created = json.dumps(responders["Respond created"])
    assert "DRAFT_CREATED" in created and "record_id" in created and "draft_id" in created
    dup = json.dumps(responders["Respond duplicate"])
    assert "RECORDED" in dup and "'duplicate'" in dup or '"duplicate"' in dup
    rej = responders["Respond rejected"]
    assert rej["parameters"]["options"].get("responseCode") == 401
    blob = WF.read_text(encoding="utf-8")
    assert "$env.AURION_STUDIO_WEBHOOK_SECRET" in blob  # referenced, never embedded


# --- 2. Aurion-side connector-result authority ------------------------------

def test_sanitize_rejects_foreign_action_id():
    from studio.integrations.webhook_delivery_v1 import sanitize_connector_result

    ok = {"ok": True, "action_id": "aid1", "status": "DRAFT_CREATED",
          "record_id": "aid1", "draft_id": "aid1"}
    assert sanitize_connector_result(ok, "aid1") is not None
    assert sanitize_connector_result(dict(ok, action_id="OTHER"), "aid1") is None
    assert sanitize_connector_result({}, "aid1") is None


def test_sanitize_whitelists_tokens_only():
    from studio.integrations.webhook_delivery_v1 import sanitize_connector_result

    dirty = {"action_id": "aid1", "status": "EVIL_STATUS",
             "record_id": "C:\\secret\\path.json", "draft_id": "ok-id_1",
             "draft_mode": "bad mode/with path", "duplicate": "yes",
             "reason_code": "has spaces and /slash"}
    out = sanitize_connector_result(dirty, "aid1")
    assert out == {"status": "", "record_id": "", "draft_id": "ok-id_1",
                   "draft_mode": "", "duplicate": True, "reason_code": ""}
    # over-long values are truncated to identifier-token length, never stored raw
    long = sanitize_connector_result({"action_id": "aid1", "draft_id": "x" * 500}, "aid1")
    assert long["draft_id"] == "x" * 64


def test_connector_result_settles_once_with_delivered(tmp_path):
    from studio.integrations.action_outbox_v1 import (
        connector_result_of,
        create_or_get_action,
        mark_attempt_result,
        transition_action,
    )

    wd = str(tmp_path)
    payload = {"action_id": "aid_settle_1", "idempotency_key": "aid_settle_1"}
    create_or_get_action(wd, order_id="o1", payload=payload)
    transition_action(wd, "aid_settle_1", "DELIVERING")
    result = {"status": "DRAFT_CREATED", "record_id": "aid_settle_1",
              "draft_id": "aid_settle_1", "draft_mode": "artifact_pending_gmail_oauth",
              "duplicate": False, "reason_code": ""}
    r = mark_attempt_result(wd, "aid_settle_1", outcome="delivered",
                            result_code="delivered", connector_result=result)
    assert r["ok"] and r["action"]["state"] == "DELIVERED"
    assert connector_result_of(r["action"])["status"] == "DRAFT_CREATED"
    # immutable afterwards: no transition may change the stored outcome
    r2 = transition_action(wd, "aid_settle_1", "DELIVERING",
                           connector_result={"status": "RECORDED"})
    assert r2["ok"] is False and r2["code"] == "already_delivered"
    from studio.integrations.action_outbox_v1 import read_action
    assert connector_result_of(read_action(wd, "aid_settle_1"))["status"] == "DRAFT_CREATED"


def test_business_outcome_labels_are_human_and_leak_free(tmp_path):
    from studio.integrations.action_outbox_v1 import (
        business_outcome_label,
        customer_status,
    )

    delivered = {"state": "DELIVERED", "action_id": "a1", "connector_result": {
        "status": "DRAFT_CREATED", "record_id": "a1", "draft_id": "a1",
        "draft_mode": "artifact_pending_gmail_oauth", "duplicate": False,
        "reason_code": ""}}
    label = business_outcome_label(delivered)
    assert "Inquiry stored" in label and "Gmail" in label
    assert customer_status(delivered, dispatch_ready=True)["label"] == label
    retry = {"state": "FAILED_RETRYABLE", "action_id": "a2", "last_result_code": "connector_unreachable"}
    proj = customer_status(retry, dispatch_ready=True)
    assert proj["status"] == "retry_available" and "retry" in proj["label"]
    for a in (delivered, retry):
        text = json.dumps(customer_status(a, dispatch_ready=True))
        for leak in ("Traceback", "C:\\", "/home/", ".aurion", "sha256="):
            assert leak not in text


def test_foreign_connector_answer_never_settles_delivered(tmp_path, monkeypatch):
    """A 200/ok response naming a DIFFERENT action_id must not settle the
    action as DELIVERED (no false business success)."""
    import studio.integrations.webhook_delivery_v1 as wdel
    from studio.integrations.action_outbox_v1 import create_or_get_action, read_action

    wd = str(tmp_path)
    create_or_get_action(wd, order_id="o1", payload={
        "action_id": "aid_foreign_1", "idempotency_key": "aid_foreign_1"})

    class _Resp:
        status = 200
        def read(self): return b'{"ok": true, "action_id": "SOMEONE_ELSE"}'
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setenv("AURION_STUDIO_WEBHOOK_URL", "http://127.0.0.1:1/hook")
    monkeypatch.setenv("AURION_STUDIO_WEBHOOK_SECRET", "s" * 32)
    monkeypatch.setattr(wdel.urllib.request, "urlopen", lambda *a, **k: _Resp())
    r = wdel.attempt_delivery(wd, "aid_foreign_1")
    rec = read_action(wd, "aid_foreign_1")
    assert rec["state"] == "FAILED_RETRYABLE"
    assert rec["last_result_code"] == "connector_result_mismatch"
    assert "connector_result" not in rec


# --- 3. live gate ------------------------------------------------------------

def test_live_business_loop_gate_when_configured():
    from tools.studio_n8n_business_loop_gate_v1 import main
    from tools.studio_real_n8n_gate_v1 import _n8n_configured

    configured, reason = _n8n_configured()
    if not configured:
        pytest.skip(f"real n8n not configured for the business loop ({reason}); "
                    "see docs/studio/N8N_LOCAL_RUNBOOK.md")
    assert main() == 0
