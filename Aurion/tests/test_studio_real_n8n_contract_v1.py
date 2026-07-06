"""Real-n8n contract tests (N1_REAL_N8N_LOCAL_BRIDGE).

Two kinds of checks:
1. Offline/static: the versioned workflow JSON is well-formed, node-only
   (no Code node — it fails in this runner), carries NO secret, verifies the
   HMAC over the raw body, and matches the Aurion signature scheme. These run
   without Docker.
2. Live: when the real n8n is reachable AND the connector is fully configured
   (secret round-trips), the standalone gate must PASS. Otherwise the live
   test SKIPS with the exact reason — it never fakes a pass.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.studio]

REPO_ROOT = Path(__file__).resolve().parents[1]
WF = REPO_ROOT / "deploy" / "n8n" / "workflows" / "aurion_client_intake_delivery_v1.json"


def test_workflow_is_wellformed_node_only_and_secret_free():
    wf = json.loads(WF.read_text(encoding="utf-8"))
    assert wf["name"] == "Aurion — Client Intake Delivery V1"
    assert wf.get("active") is False  # imported inactive; activation is explicit
    types = [n["type"] for n in wf["nodes"]]
    # required node kinds
    assert "n8n-nodes-base.webhook" in types
    assert "n8n-nodes-base.crypto" in types
    assert "n8n-nodes-base.if" in types
    assert "n8n-nodes-base.removeDuplicates" in types
    assert "n8n-nodes-base.respondToWebhook" in types
    # the JS Code node is intentionally NOT used (it fails in this n8n runner)
    assert "n8n-nodes-base.code" not in types
    # webhook must capture the raw body so the HMAC is over the exact bytes
    wh = next(n for n in wf["nodes"] if n["type"] == "n8n-nodes-base.webhook")
    assert wh["parameters"]["options"].get("rawBody") is True
    assert wh["parameters"]["path"] == "aurion-client-intake-v1"
    # the secret is referenced only via $env, never embedded
    blob = WF.read_text(encoding="utf-8")
    assert "$env.AURION_STUDIO_WEBHOOK_SECRET" in blob
    for leak in ("TESTSECRET", "secret123", "-----BEGIN"):
        assert leak not in blob


def test_hmac_scheme_matches_aurion_signing():
    """The signature Aurion sends is HMAC-SHA256 over canonical_dumps bytes;
    the workflow HMACs the raw request body — so the schemes coincide."""
    from aurion_core.canonical_json import canonical_dumps
    from studio.integrations.webhook_delivery_v1 import sign_payload

    payload = {"b": 2, "a": 1, "action_id": "x"}
    body = canonical_dumps(payload).encode("utf-8")
    expected = "sha256=" + hmac.new(b"S", body, hashlib.sha256).hexdigest()
    assert sign_payload("S", body) == expected


def test_validation_field_list_covers_required_fields():
    wf = json.loads(WF.read_text(encoding="utf-8"))
    if_node = next(n for n in wf["nodes"] if n["type"] == "n8n-nodes-base.if")
    blob = json.dumps(if_node)
    for field in ("schema", "action_id", "idempotency_key", "action_type",
                  "order_id", "run_id", "business_name", "desired_output",
                  "client_reply_draft", "approval_binding"):
        assert field in blob, field


def test_live_real_n8n_gate_when_configured():
    from tools.studio_real_n8n_gate_v1 import _n8n_configured, main

    configured, reason = _n8n_configured()
    if not configured:
        pytest.skip(f"real n8n not configured for the live contract ({reason}); "
                    "see docs/studio/N8N_LOCAL_RUNBOOK.md")
    assert main() == 0
