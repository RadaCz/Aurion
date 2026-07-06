"""STUDIO_FIRST_WORKING_AUTOMATION: outbox authority, mock receiver contract,
config-required behaviour, public path-leak regression, and the end-to-end
gate wrapper."""

from __future__ import annotations

import json
import os
import socket
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from studio.integrations.action_outbox_v1 import (
    ST_DELIVERED,
    ST_FAILED_FINAL,
    ST_FAILED_RETRYABLE,
    ST_QUEUED,
    compute_action_id,
    create_or_get_action,
    find_action_for_order,
    mark_attempt_result,
    read_action,
    transition_action,
)
from studio.persistence.locks_v1 import MalformedAuthorityState

pytestmark = [pytest.mark.studio]

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads(
    (REPO_ROOT / "studio" / "templates" / "client_intake_agent_v1" / "sample_input.json").read_text(encoding="utf-8")
)


def _payload(**over):
    base = {
        "schema": "client_intake_delivery_payload_v1",
        "action_id": "aid0000000000001",
        "action_type": "client_intake_delivery_v1",
        "order_id": "o1",
        "run_id": "r1",
        "idempotency_key": "aid0000000000001",
    }
    base.update(over)
    return base


# ---------------------------------------------------------------- outbox

def test_action_id_is_bound_to_run_and_artifacts():
    a = compute_action_id(order_id="o1", run_id="r1", contract_sha256="c", outputs_manifest_sha256="m", action_type="t")
    assert a == compute_action_id(order_id="o1", run_id="r1", contract_sha256="c", outputs_manifest_sha256="m", action_type="t")
    assert a != compute_action_id(order_id="o1", run_id="r2", contract_sha256="c", outputs_manifest_sha256="m", action_type="t")
    assert a != compute_action_id(order_id="o1", run_id="r1", contract_sha256="c2", outputs_manifest_sha256="m", action_type="t")


def test_create_is_idempotent_and_never_resets(tmp_path):
    wd = str(tmp_path)
    r1 = create_or_get_action(wd, order_id="o1", payload=_payload())
    assert r1["created"] is True and r1["action"]["state"] == ST_QUEUED
    transition_action(wd, "aid0000000000001", "DELIVERING")
    transition_action(wd, "aid0000000000001", ST_DELIVERED)
    r2 = create_or_get_action(wd, order_id="o1", payload=_payload())
    assert r2["created"] is False and r2["action"]["state"] == ST_DELIVERED


def test_delivered_is_immutable(tmp_path):
    wd = str(tmp_path)
    create_or_get_action(wd, order_id="o1", payload=_payload())
    transition_action(wd, "aid0000000000001", "DELIVERING")
    assert transition_action(wd, "aid0000000000001", ST_DELIVERED)["ok"] is True
    # cannot regress or redeliver
    assert transition_action(wd, "aid0000000000001", "DELIVERING")["code"] == "already_delivered"
    assert transition_action(wd, "aid0000000000001", ST_DELIVERED)["ok"] is True  # idempotent no-op


def test_lifecycle_transitions_are_strict(tmp_path):
    wd = str(tmp_path)
    create_or_get_action(wd, order_id="o1", payload=_payload())
    # QUEUED -> DELIVERED is not allowed directly
    assert transition_action(wd, "aid0000000000001", ST_DELIVERED)["code"] == "invalid_transition"


def test_retry_bound_becomes_failed_final(tmp_path):
    wd = str(tmp_path)
    create_or_get_action(wd, order_id="o1", payload=_payload())
    last = None
    for _ in range(6):
        transition_action(wd, "aid0000000000001", "DELIVERING")
        last = mark_attempt_result(wd, "aid0000000000001", outcome="retryable", result_code="e")
        if last["action"]["state"] == ST_FAILED_FINAL:
            break
    assert last["action"]["state"] == ST_FAILED_FINAL


def test_malformed_action_fails_closed(tmp_path):
    wd = str(tmp_path)
    d = Path(wd, ".aurion", "status", "agent_actions")
    d.mkdir(parents=True)
    (d / "bad.json").write_text("{broken", encoding="utf-8")
    assert read_action(wd, "bad")["state"] == "MALFORMED"
    with pytest.raises(MalformedAuthorityState):
        create_or_get_action(wd, order_id="o1", payload=_payload(action_id="bad"))
    assert find_action_for_order(wd, "o1")["state"] == "MALFORMED"


def test_reads_never_mutate(tmp_path):
    wd = str(tmp_path)
    create_or_get_action(wd, order_id="o1", payload=_payload())
    p = Path(wd, ".aurion", "status", "agent_actions", "aid0000000000001.json")
    before = p.read_bytes()
    read_action(wd, "aid0000000000001")
    find_action_for_order(wd, "o1")
    assert p.read_bytes() == before


# ---------------------------------------------------------------- receiver + webhook

def test_mock_receiver_scenarios_and_webhook_mapping(tmp_path, monkeypatch):
    from tools.mock_n8n_receiver_v1 import MockReceiver
    from studio.integrations import webhook_delivery_v1 as wd_mod

    rx = MockReceiver(secret="s")
    rx.start()
    monkeypatch.setenv("AURION_STUDIO_WEBHOOK_URL", rx.url)
    monkeypatch.setenv("AURION_STUDIO_WEBHOOK_SECRET", "s")
    try:
        wd = str(tmp_path)

        def fresh(aid, mode=None):
            create_or_get_action(wd, order_id=aid, payload=_payload(action_id=aid, order_id=aid, idempotency_key=aid))
            if mode:
                rx.set_mode(aid, mode)
            return aid

        # success
        a = fresh("aid_success_00001")
        res = wd_mod.attempt_delivery(wd, a)
        assert res["action"]["state"] == ST_DELIVERED and rx.effect_count[a] == 1
        # duplicate delivery attempt -> still one effect (already delivered no-op)
        wd_mod.attempt_delivery(wd, a)
        assert rx.effect_count[a] == 1

        # temp then success
        b = fresh("aid_temp_000001", "temp_then_success")
        assert wd_mod.attempt_delivery(wd, b)["action"]["state"] == ST_FAILED_RETRYABLE
        assert wd_mod.attempt_delivery(wd, b)["action"]["state"] == ST_DELIVERED
        assert rx.effect_count[b] == 1

        # permanent
        c = fresh("aid_perm_000001", "permanent")
        assert wd_mod.attempt_delivery(wd, c)["action"]["state"] == ST_FAILED_FINAL

        # malformed response -> retryable
        d = fresh("aid_malf_000001", "malformed")
        assert wd_mod.attempt_delivery(wd, d)["action"]["state"] == ST_FAILED_RETRYABLE
    finally:
        rx.stop()


def test_no_webhook_configured_is_configuration_required(tmp_path, monkeypatch):
    from studio.integrations import webhook_delivery_v1 as wd_mod

    monkeypatch.delenv("AURION_STUDIO_WEBHOOK_URL", raising=False)
    wd = str(tmp_path)
    create_or_get_action(wd, order_id="o1", payload=_payload())
    res = wd_mod.attempt_delivery(wd, "aid0000000000001")
    assert res["code"] == "configuration_required"
    # nothing lost: action stays queued
    assert read_action(wd, "aid0000000000001")["state"] == ST_QUEUED


# ---------------------------------------------------------------- public path-leak regression

def _free_port():
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()


def test_customer_responses_never_leak_paths(monkeypatch):
    """Even when the workdir is a scary D:\\secret\\... style path, customer
    JSON must never echo it, a token, a password or exception text."""
    from studio.auth import create_user
    from studio.http_api import serve

    with tempfile.TemporaryDirectory(prefix="D_secret_leaktest_") as wd:
        create_user(wd, "novum", "pw_customer_x", roles=["user"])
        port = _free_port()
        threading.Thread(target=serve, args=(wd, "127.0.0.1", port), daemon=True).start()
        base = f"http://127.0.0.1:{port}"
        for _ in range(50):
            try:
                if urllib.request.urlopen(base + "/health", timeout=2).status == 200:
                    break
            except (OSError, urllib.error.URLError):
                time.sleep(0.1)

        def jreq(path, method="GET", body=None, token=""):
            data = json.dumps(body).encode() if body is not None else None
            r = urllib.request.Request(base + path, data=data, method=method)
            r.add_header("Content-Type", "application/json")
            if token:
                r.add_header("Authorization", "Bearer " + token)
            try:
                with urllib.request.urlopen(r, timeout=10) as resp:
                    return resp.status, resp.read().decode("utf-8")
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode("utf-8", errors="replace")

        _, jt = jreq("/auth/login", "POST", {"user_id": "novum", "password": "pw_customer_x"})
        tok = json.loads(jt)["token"]
        jreq("/intake", "POST", {"order_id": "leak_o", "product_id": "client_intake_agent_v1",
                                 "options": {"business_name": "X"}}, tok)
        jreq("/agent/orders/leak_o/run", "POST", {"intake": SAMPLE}, tok)

        bodies = []
        for path, m, b in [
            ("/agent/orders/leak_o/status", "GET", None),
            ("/agent/orders/leak_o/action-status", "GET", None),
            ("/agent/orders/leak_o/dispatch", "POST", {}),
            ("/agent/orders/does_not_exist/action-status", "GET", None),
        ]:
            _, body = jreq(path, m, b, tok)
            bodies.append(body)
        blob = "\n".join(bodies)
        for marker in (wd, wd.replace("\\", "/"), "secret", "Traceback", "pw_customer_x", tok, ".py\""):
            assert marker not in blob, marker


# ---------------------------------------------------------------- launcher safety

def test_launcher_refuses_repo_and_root_workdirs():
    from tools import studio_pilot_launcher_v1 as L

    with pytest.raises(SystemExit):
        L._guard_workdir(L.ROOT / "studio" / "pilot_wd")   # inside repo
    with pytest.raises(SystemExit):
        L._guard_workdir(Path(L.ROOT.anchor))              # filesystem root
    # a persistent dir outside the repo is accepted
    L._guard_workdir(Path(tempfile.gettempdir()) / "aurion_pilot_ok")


def test_launcher_refuses_weak_or_missing_credentials(tmp_path, monkeypatch):
    from tools import studio_pilot_launcher_v1 as L

    for var in ("AURION_PILOT_CUSTOMER", "AURION_PILOT_CUSTOMER_PW",
                "AURION_PILOT_ADMIN", "AURION_PILOT_ADMIN_PW"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(SystemExit):
        L._bootstrap_users(tmp_path)  # missing creds
    monkeypatch.setenv("AURION_PILOT_CUSTOMER", "novum")
    monkeypatch.setenv("AURION_PILOT_CUSTOMER_PW", "demo")   # weak
    monkeypatch.setenv("AURION_PILOT_ADMIN", "operator")
    monkeypatch.setenv("AURION_PILOT_ADMIN_PW", "strong_pw_123")
    with pytest.raises(SystemExit):
        L._bootstrap_users(tmp_path)


# ---------------------------------------------------------------- gate wrapper

def test_studio_first_working_automation_gate_passes():
    from tools.studio_first_working_automation_gate_v1 import main

    assert main() == 0
