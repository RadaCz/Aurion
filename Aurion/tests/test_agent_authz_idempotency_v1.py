"""HTTP authorization + idempotency for the agent service (AGENT_SERVICE_MVP).

Real studio.http_api server; production auth store (per-user workdirs)."""

from __future__ import annotations

import json
import socket
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from studio.auth import create_user
from studio.http_api import serve
from tests._helpers.http_client import http_request

pytestmark = [pytest.mark.api, pytest.mark.studio]

SAMPLE = json.loads(
    (Path(__file__).resolve().parents[1] / "studio" / "templates" / "client_intake_agent_v1" / "sample_input.json")
    .read_text(encoding="utf-8")
)


def _free_port() -> int:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()


def _req(url, method="GET", body=None, token=""):
    u = urlsplit(url)
    path = u.path or "/"
    if u.query:
        path += "?" + u.query
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    st, raw, _ = http_request(
        str(u.hostname), int(u.port or 80), method, path,
        body=body, headers=headers, timeout_seconds=30,
    )
    return st, raw


def _jreq(url, method="GET", body=None, token=""):
    st, raw = _req(url, method, body, token)
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        obj = {}
    return st, obj if isinstance(obj, dict) else {}


def _wait(base):
    try:
        return _req(f"{base}/health")[0] == 200
    except AssertionError:
        return False


@pytest.fixture(scope="module")
def auth_server():
    with tempfile.TemporaryDirectory() as wd:
        create_user(wd, "owner", "pw_owner", roles=["admin", "user"])
        create_user(wd, "other", "pw_other", roles=["user"])
        port = _free_port()
        threading.Thread(target=serve, args=(wd, "127.0.0.1", port), daemon=True).start()
        base = f"http://127.0.0.1:{port}"
        assert _wait(base)
        _, jo = _jreq(f"{base}/auth/login", "POST", {"user_id": "owner", "password": "pw_owner"})
        _, jt = _jreq(f"{base}/auth/login", "POST", {"user_id": "other", "password": "pw_other"})
        tok_owner, tok_other = jo["token"], jt["token"]
        st, j = _jreq(f"{base}/intake", "POST",
                      {"order_id": "authz_o1", "product_id": "client_intake_agent_v1",
                       "options": {"business_name": "T"}}, token=tok_owner)
        assert st == 200 and j.get("status") == "ok", j
        yield {"base": base, "wd": wd, "owner": tok_owner, "other": tok_other, "oid": "authz_o1"}


def test_unauthenticated_agent_routes_401(auth_server):
    s = auth_server
    assert _jreq(f"{s['base']}/agent/orders/{s['oid']}/status")[0] == 401
    assert _jreq(f"{s['base']}/agent/orders/{s['oid']}/run", "POST", {"intake": SAMPLE})[0] == 401


@pytest.mark.parametrize("route,method,body", [
    ("status", "GET", None),
    ("bundle", "GET", None),
    ("run", "POST", {"intake": {}}),
    ("approve", "POST", {}),
    ("finalize", "POST", {}),
    ("downloaded", "POST", {}),
    ("revise", "POST", {}),
])
def test_foreign_order_is_403_and_existence_hidden(auth_server, route, method, body):
    s = auth_server
    st, j = _jreq(f"{s['base']}/agent/orders/{s['oid']}/{route}", method, body, token=s["other"])
    assert st == 403 and j.get("code") == "forbidden", (st, j)


def test_run_idempotent_and_approval_flow_enforced(auth_server):
    s = auth_server
    base, oid, tok = s["base"], s["oid"], s["owner"]

    st, j1 = _jreq(f"{base}/agent/orders/{oid}/run", "POST", {"intake": SAMPLE}, token=tok)
    assert st == 200 and j1["verdict"] == "AGENT_RUN_PASS" and j1["duplicate"] is False

    st, j2 = _jreq(f"{base}/agent/orders/{oid}/run", "POST", {"intake": SAMPLE}, token=tok)
    assert st == 200 and j2["duplicate"] is True and j2["run_id"] == j1["run_id"]

    # exactly one run in the per-user workdir log
    log = Path(s["wd"]) / "users" / "owner" / ".aurion" / "logs" / "agent_runs.jsonl"
    assert len([ln for ln in log.read_text(encoding="utf-8").splitlines() if ln.strip()]) == 1

    # delivery before approval -> reject (finalize gate) and GET is not
    # available before an explicit finalize (A1.1 read-only GET).
    st, j = _jreq(f"{base}/agent/orders/{oid}/finalize", "POST", {}, token=tok)
    assert st == 409 and j["code"] == "approval_required"
    st, j = _jreq(f"{base}/agent/orders/{oid}/bundle", token=tok)
    assert st == 409 and j["code"] == "not_finalized"

    # legacy approve now requires the reviewed-approval contract (A2.2.1)
    st, j = _jreq(f"{base}/agent/orders/{oid}/approve", "POST", {}, token=tok)
    assert st == 409 and j["code"] == "review_ack_required"

    # non-admin cannot approve
    st, _ = _jreq(f"{base}/intake", "POST",
                  {"order_id": "other_own", "product_id": "client_intake_agent_v1",
                   "options": {"business_name": "T"}}, token=s["other"])
    st, _ = _jreq(f"{base}/agent/orders/other_own/run", "POST", {"intake": SAMPLE}, token=s["other"])
    st, j = _jreq(f"{base}/agent/orders/other_own/approve", "POST", {}, token=s["other"])
    assert st == 403

    # admin reviewed approval is idempotent
    def _reviewed(token):
        st, pk = _jreq(f"{base}/agent/operator/orders/owner/{oid}/review", "GET", None, token)
        assert st == 200, pk
        body = {"review_ack": True, "expected_run_id": pk["run_id"],
                "expected_contract_sha256": pk["contract_sha256"],
                "expected_outputs_manifest_sha256": pk["outputs_manifest_sha256"]}
        return _jreq(f"{base}/agent/orders/{oid}/approve", "POST", body, token)

    st, j = _reviewed(tok)
    assert st == 200 and j["approved"] is True and j["duplicate"] is False
    st, j = _reviewed(tok)
    assert st == 200 and j["duplicate"] is True

    # payment gate still applies after approval (on the finalize path)
    st, j = _jreq(f"{base}/agent/orders/{oid}/finalize", "POST", {}, token=tok)
    assert st == 402 and j["code"] == "payment_required"

    # pay via production endpoint, finalize once, then download twice: byte-stable
    st, j = _jreq(f"{base}/pay", "POST", {"order_id": oid, "adapter": "local_marker", "payload": {}}, token=tok)
    assert st == 200 and j.get("status") == "ok"
    st, j = _jreq(f"{base}/agent/orders/{oid}/finalize", "POST", {}, token=tok)
    assert st == 200 and j.get("status") == "ok", j
    st1, raw1 = _req(f"{base}/agent/orders/{oid}/bundle", token=tok)
    st2, raw2 = _req(f"{base}/agent/orders/{oid}/bundle", token=tok)
    assert st1 == st2 == 200 and raw1 == raw2 and len(raw1) > 0
    st, j = _jreq(f"{base}/agent/orders/{oid}/downloaded", "POST", {}, token=tok)
    assert st == 200 and j.get("status") == "ok"


def test_error_responses_contain_no_exception_text(auth_server):
    s = auth_server
    bodies = []
    for url, method, body, tok in [
        (f"{s['base']}/agent/orders/{s['oid']}/status", "GET", None, s["other"]),
        (f"{s['base']}/agent/orders/does_not_exist/bundle", "GET", None, s["owner"]),
        (f"{s['base']}/agent/orders/{s['oid']}/run", "POST", {"intake": 42}, s["owner"]),
    ]:
        _, raw = _req(url, method, body, tok)
        bodies.append(raw.decode("utf-8", errors="replace"))
    for b in bodies:
        assert "Traceback" not in b and ".py" not in b and "Exception" not in b, b
