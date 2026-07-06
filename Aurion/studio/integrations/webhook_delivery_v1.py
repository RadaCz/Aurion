"""Webhook delivery V1 (STUDIO_FIRST_WORKING_AUTOMATION).

Delivers one outbox action to the configured automation connector (a future
n8n webhook; today the mock receiver). Configuration comes ONLY from the
environment — nothing is hardcoded:

    AURION_STUDIO_WEBHOOK_URL     e.g. http://127.0.0.1:<port>/webhook
    AURION_STUDIO_WEBHOOK_SECRET  shared HMAC secret

When no URL is configured, NO external request happens: the attempt settles
as `configuration_required`, the action stays QUEUED (result code only, no
attempt consumed) and nothing is lost.

Transport rules:
- payload is canonical JSON; the signature header
  `X-Aurion-Signature: sha256=<hmac_sha256(secret, body)>` authenticates it
- the receiver deduplicates by action_id / idempotency_key, so a crash after
  the receiver accepted but before the local settle is healed by retrying
  the SAME key: the receiver answers duplicate-success and the action
  settles DELIVERED without a second effect
- outcome mapping (bounded by the outbox MAX_ATTEMPTS):
    2xx + {"ok": true}            -> delivered (incl. duplicate=true)
    4xx / {"permanent": true}     -> permanent  -> FAILED_FINAL
    5xx / timeout / conn error /
    malformed response            -> retryable  -> FAILED_RETRYABLE
- the network timeout is operational transport metadata, not business truth.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps
from studio.integrations.action_outbox_v1 import (
    ST_DELIVERING,
    mark_attempt_result,
    read_action,
    transition_action,
)

ENV_URL = "AURION_STUDIO_WEBHOOK_URL"
ENV_SECRET = "AURION_STUDIO_WEBHOOK_SECRET"

RC_CONFIGURATION_REQUIRED = "configuration_required"

_TIMEOUT_SECONDS = 10.0  # operational transport bound only


def webhook_config() -> Dict[str, str]:
    return {
        "url": str(os.environ.get(ENV_URL) or "").strip(),
        "secret": str(os.environ.get(ENV_SECRET) or "").strip(),
    }


def sign_payload(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


# Connector business-result statuses we accept verbatim (anything else is
# dropped — the outbox never stores free-form connector text).
_RESULT_STATUSES = ("RECORDED", "DRAFT_CREATED", "FAILED_RETRYABLE")
_TOKEN_RE = re.compile(r"[A-Za-z0-9_.:-]*\Z")


def _token(value: Any) -> str:
    s = str(value or "")[:64]
    return s if _TOKEN_RE.match(s) else ""


def sanitize_connector_result(obj: Dict[str, Any], action_id: str) -> Optional[Dict[str, Any]]:
    """Whitelist the connector's business result for authoritative storage.

    None when the result names a FOREIGN action_id (a connector answering
    for a different action is never accepted as this action's outcome).
    Values are short identifier tokens only — no paths, no free text.
    """
    if str(obj.get("action_id") or "") != str(action_id):
        return None
    status = str(obj.get("status") or "")
    return {
        "status": status if status in _RESULT_STATUSES else "",
        "record_id": _token(obj.get("record_id")),
        "draft_id": _token(obj.get("draft_id")),
        "draft_mode": _token(obj.get("draft_mode")),
        "duplicate": bool(obj.get("duplicate")),
        "reason_code": _token(obj.get("reason_code")),
    }


def attempt_delivery(workdir: str, action_id: str) -> Dict[str, Any]:
    """Perform at most ONE delivery attempt for the action. Returns the
    refreshed action record wrapper {ok, action, code}.

    Safe to call repeatedly: DELIVERED is immutable; unconfigured connector
    leaves the action QUEUED with `configuration_required`.
    """
    cfg = webhook_config()
    rec = read_action(workdir, action_id)
    if rec is None or rec.get("state") not in ("QUEUED", "FAILED_RETRYABLE", "DELIVERING"):
        # DELIVERED (idempotent no-op) / malformed / missing: nothing to send.
        return {"ok": rec is not None and rec.get("state") == "DELIVERED",
                "action": rec, "code": "" if rec else "action_missing"}

    if not cfg["url"]:
        # No connector configured: no request, no attempt burned, no loss.
        r = transition_action(workdir, action_id, rec["state"] if rec["state"] != "DELIVERING" else "FAILED_RETRYABLE",
                              result_code=RC_CONFIGURATION_REQUIRED)
        return {"ok": False, "action": (r.get("action") or rec), "code": RC_CONFIGURATION_REQUIRED}

    start = transition_action(workdir, action_id, ST_DELIVERING)
    if not start.get("ok"):
        return start
    payload = start["action"].get("payload") or {}
    body = canonical_dumps(payload).encode("utf-8")

    req = urllib.request.Request(cfg["url"], data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Aurion-Signature", sign_payload(cfg["secret"], body))
    req.add_header("X-Aurion-Idempotency-Key", str(payload.get("idempotency_key") or ""))

    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT_SECONDS) as resp:
            raw = resp.read()
            status = int(resp.status)
    except urllib.error.HTTPError as e:
        status = int(e.code)
        raw = e.read()
    except (urllib.error.URLError, OSError):
        return mark_attempt_result(workdir, action_id, outcome="retryable",
                                   result_code="connector_unreachable")

    try:
        obj = json.loads(raw.decode("utf-8"))
        obj = obj if isinstance(obj, dict) else None
    except (ValueError, UnicodeDecodeError):
        obj = None

    if 200 <= status < 300 and obj is not None and obj.get("ok") is True:
        result = sanitize_connector_result(obj, action_id)
        if result is None:
            # Success claimed for a DIFFERENT action: never settle on it.
            return mark_attempt_result(workdir, action_id, outcome="retryable",
                                       result_code="connector_result_mismatch")
        code = "delivered_duplicate" if obj.get("duplicate") else "delivered"
        return mark_attempt_result(workdir, action_id, outcome="delivered",
                                   result_code=code, connector_result=result)
    if (400 <= status < 500) or (obj is not None and obj.get("permanent") is True):
        return mark_attempt_result(workdir, action_id, outcome="permanent",
                                   result_code="connector_rejected")
    if obj is None:
        return mark_attempt_result(workdir, action_id, outcome="retryable",
                                   result_code="connector_malformed_response")
    return mark_attempt_result(workdir, action_id, outcome="retryable",
                               result_code="connector_error")
