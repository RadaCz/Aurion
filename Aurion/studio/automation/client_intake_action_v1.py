"""Client intake delivery action V1 (STUDIO_FIRST_WORKING_AUTOMATION).

Builds the ONE outbound automation action for an approved, paid, verified
Client Intake Agent order. This module is authority glue only: every check
delegates to the existing SSOTs (run log, approval binding, delivery gate,
payment entitlement, bundle verifier) — it invents nothing.

An action may be created only when ALL of these hold:
- latest run verdict is deliverable (PASS, or ESCALATED with approval),
- a human approval exists and its binding matches the current run+artifacts,
- payment entitlement is satisfied,
- the delivery bundle builds/verifies (built through the normal finalize
  authority if not present yet),
- the order belongs to the authenticated customer (checked by the caller's
  routing layer — per-user workdir + ownership 403).

The payload is a whitelist of customer-facing scalars. It must never contain
absolute paths, tokens, passwords, exception text or arbitrary internal
files.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional, Tuple

from studio.agents.artifact_binding_v1 import compute_artifact_binding
from studio.agents.client_intake_agent_v1 import agent_dir
from studio.agents.order_phases_v1 import get_approval
from studio.delivery.agent_delivery_bundle_v1 import (
    bundle_out_rel,
    check_delivery_allowed,
    verify_agent_delivery_bundle,
)
from studio.integrations.action_outbox_v1 import (
    ACTION_TYPE_CLIENT_INTAKE_DELIVERY,
    compute_action_id,
)
from studio.monitoring.agent_run_log_v1 import latest_run_record

ACTION_PAYLOAD_SCHEMA_ID = "client_intake_delivery_payload_v1"

_MAX_TEXT = 8 * 1024


def _read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read(_MAX_TEXT)
    except (OSError, UnicodeDecodeError):
        return ""


def _read_json_field(path: str, field: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            obj = json.load(f)
        return str(obj.get(field) or "") if isinstance(obj, dict) else ""
    except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
        return ""


def _business_name(workdir: str, order_id: str) -> str:
    p = os.path.join(workdir, "orders", f"{order_id}.json")
    try:
        with open(p, "r", encoding="utf-8-sig") as f:
            obj = json.load(f)
        opts = (((obj or {}).get("order_data") or {}).get("full_spec") or {}).get("options") or {}
        return str(opts.get("business_name") or "")
    except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
        return ""


def _owner_label(workdir: str) -> str:
    """Safe tenant label: the per-user segment of the workdir, never a path."""
    norm = os.path.normpath(workdir).replace("\\", "/")
    parts = norm.split("/")
    if len(parts) >= 2 and parts[-2] == "users":
        return parts[-1]
    return "local"


def _read_json_obj(path: str) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            obj = json.load(f)
        return obj if isinstance(obj, dict) else {}
    except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
        return {}


def check_dispatch_allowed(workdir: str, order_id: str, *, entitlement_paid: bool) -> Dict[str, Any]:
    """All authority gates for creating/dispatching the action. {ok, code}."""
    gate = check_delivery_allowed(workdir, order_id)
    if not gate.get("ok"):
        return {"ok": False, "code": str(gate.get("code") or "not_deliverable")}
    if not entitlement_paid:
        return {"ok": False, "code": "payment_required"}
    zip_path = os.path.join(workdir, bundle_out_rel(order_id))
    if not os.path.isfile(zip_path):
        return {"ok": False, "code": "not_finalized"}
    if not verify_agent_delivery_bundle(zip_path).get("ok"):
        return {"ok": False, "code": "verify_failed"}
    return {"ok": True, "code": ""}


def build_action_payload(workdir: str, order_id: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """(payload, code). Assembled only from verified artifacts; no paths."""
    run = latest_run_record(workdir, order_id)
    if run is None:
        return None, "run_required"
    approval = get_approval(workdir, order_id)
    binding = compute_artifact_binding(workdir, order_id)
    adir = agent_dir(workdir, order_id)

    scope = _read_text(os.path.join(adir, "outputs", "scope.md"))
    scope_summary = "\n".join(scope.splitlines()[:40])[:2048]
    discovery = _read_json_obj(os.path.join(adir, "discovery.json"))
    risk = _read_json_obj(os.path.join(adir, "risk_report.json"))
    required_inputs = [str(x) for x in (discovery.get("required_inputs") or []) if isinstance(x, str)][:20]
    payload = {
        "schema": ACTION_PAYLOAD_SCHEMA_ID,
        "action_id": compute_action_id(
            order_id=order_id,
            run_id=str(binding.get("run_id") or ""),
            contract_sha256=str(binding.get("contract_sha256") or ""),
            outputs_manifest_sha256=str(binding.get("outputs_manifest_sha256") or ""),
            action_type=ACTION_TYPE_CLIENT_INTAKE_DELIVERY,
        ),
        "action_type": ACTION_TYPE_CLIENT_INTAKE_DELIVERY,
        "order_id": str(order_id),
        "run_id": str(binding.get("run_id") or ""),
        "business_name": _business_name(workdir, order_id),
        "desired_output": _read_json_field(os.path.join(adir, "discovery.json"), "desired_output")[:2048],
        "client_reply_draft": _read_text(os.path.join(adir, "outputs", "client_reply_draft.md"))[:_MAX_TEXT],
        "scope_summary": scope_summary,
        # business-record fields (N8N business loop): customer-safe scalars only
        "owner_id": _owner_label(workdir),
        "recurring_task": str(discovery.get("recurring_task") or "")[:1024],
        "frequency": str(discovery.get("frequency") or "")[:512],
        "required_inputs": required_inputs,
        "risk_level": str(risk.get("risk_level") or ""),
        "approval_status": "approved",
        "sequence": int(run.get("finished_at") or 0),
        "approval_binding": {
            "run_id": str(approval.get("run_id") or ""),
            "contract_sha256": str(approval.get("contract_sha256") or ""),
            "outputs_manifest_sha256": str(approval.get("outputs_manifest_sha256") or ""),
        },
    }
    payload["idempotency_key"] = payload["action_id"]
    return payload, ""
