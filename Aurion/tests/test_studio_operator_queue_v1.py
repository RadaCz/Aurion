"""Operator approval queue (A2): admin-only cross-tenant projection +
delegated approval over the real HTTP API."""

from __future__ import annotations

import hashlib
import json
import os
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

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads(
    (REPO_ROOT / "studio" / "templates" / "client_intake_agent_v1" / "sample_input.json")
    .read_text(encoding="utf-8")
)


def _free_port() -> int:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()


def _req(base, path, method="GET", body=None, token="", origin=None):
    parsed = urlsplit(base)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if origin is not None:
        headers["Origin"] = origin
    status, raw, _ = http_request(
        parsed.hostname or "127.0.0.1",
        int(parsed.port or 80),
        method,
        path,
        body=body,
        headers=headers,
        timeout_seconds=30,
    )
    return status, raw


def _jreq(base, path, method="GET", body=None, token="", origin=None):
    st, raw = _req(base, path, method, body, token, origin=origin)
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        obj = {}
    return st, obj if isinstance(obj, dict) else {}


def _review(base, owner, oid, token, origin=None):
    return _jreq(base, f"/agent/operator/orders/{owner}/{oid}/review", token=token, origin=origin)


def _approve_body(packet):
    return {
        "review_ack": True,
        "expected_run_id": packet["run_id"],
        "expected_contract_sha256": packet["contract_sha256"],
        "expected_outputs_manifest_sha256": packet["outputs_manifest_sha256"],
    }


def _reviewed_approve(base, owner, oid, token, origin=None):
    """The full A2.2 operator flow: load the review packet, approve with the
    exact binding that was reviewed."""
    st, packet = _review(base, owner, oid, token)
    assert st == 200, packet
    return _jreq(base, f"/agent/operator/orders/{owner}/{oid}/approve", "POST",
                 _approve_body(packet), token, origin=origin)


def _wait(base):
    return _req(base, "/health")[0] == 200


@pytest.fixture(scope="module")
def stack():
    """Auth-enabled server with admin + two customers and seeded orders:
    cust_a/ord_a AGENT_RUN_PASS awaiting, cust_b/ord_b AGENT_RUN_ESCALATED
    awaiting, cust_a/plain_cli non-agent order."""
    with tempfile.TemporaryDirectory() as wd:
        create_user(wd, "admin", "pw_admin", roles=["admin", "user"])
        create_user(wd, "cust_a", "pw_a", roles=["user"])
        create_user(wd, "cust_b", "pw_b", roles=["user"])
        port = _free_port()
        threading.Thread(target=serve, args=(wd, "127.0.0.1", port), daemon=True).start()
        base = f"http://127.0.0.1:{port}"
        assert _wait(base)
        toks = {}
        for u, p in (("admin", "pw_admin"), ("cust_a", "pw_a"), ("cust_b", "pw_b")):
            st, j = _jreq(base, "/auth/login", "POST", {"user_id": u, "password": p})
            assert st == 200, j
            toks[u] = j["token"]

        st, j = _jreq(base, "/intake", "POST",
                      {"order_id": "ord_a", "product_id": "client_intake_agent_v1",
                       "options": {"business_name": "A"}}, toks["cust_a"])
        assert st == 200 and j.get("status") == "ok", j
        st, j = _jreq(base, "/agent/orders/ord_a/run", "POST", {"intake": SAMPLE}, toks["cust_a"])
        assert j.get("verdict") == "AGENT_RUN_PASS", j

        amb = dict(SAMPLE)
        amb["desired_output"] = "anything"
        st, j = _jreq(base, "/intake", "POST",
                      {"order_id": "ord_b", "product_id": "client_intake_agent_v1",
                       "options": {"business_name": "B"}}, toks["cust_b"])
        st, j = _jreq(base, "/agent/orders/ord_b/run", "POST", {"intake": amb}, toks["cust_b"])
        assert j.get("verdict") == "AGENT_RUN_ESCALATED", j

        st, j = _jreq(base, "/intake", "POST",
                      {"order_id": "plain_cli", "template_id": "python_cli",
                       "options": {"tool_name": "t", "entrypoint": "t"}}, toks["cust_a"])
        assert st == 200, j

        yield {"base": base, "wd": wd, "toks": toks}


def test_admin_sees_both_customers_pending_and_non_agent_is_excluded(stack):
    st, q = _jreq(stack["base"], "/agent/operator/approval-queue", token=stack["toks"]["admin"])
    assert st == 200 and q["schema"] == "agent_operator_queue_v1"
    ids = [(i["owner_id"], i["order_id"]) for i in q["items"]]
    assert ("cust_a", "ord_a") in ids and ("cust_b", "ord_b") in ids
    assert all(oid != "plain_cli" for _, oid in ids)  # non-agent order excluded
    # deterministic order: escalated awaiting first, then pass awaiting
    assert ids[0] == ("cust_b", "ord_b") and ids[1] == ("cust_a", "ord_a")
    assert q["counts"]["pending"] == 2 and q["counts"]["escalated"] == 1


def test_customer_and_anonymous_cannot_use_operator_routes(stack):
    base, toks = stack["base"], stack["toks"]
    st, j = _jreq(base, "/agent/operator/approval-queue", token=toks["cust_a"])
    assert st == 403 and j["code"] == "forbidden"
    st, _ = _req(base, "/agent/operator/approval-queue")
    assert st == 401
    # customer cannot approve a foreign order via the operator route
    st, j = _jreq(base, "/agent/operator/orders/cust_a/ord_a/approve", "POST", {}, toks["cust_b"])
    assert st == 403 and j["code"] == "forbidden"
    # unknown owner never resolves to a path; uniform forbidden
    st, j = _jreq(base, "/agent/operator/orders/ghost/ord_a/status", token=toks["admin"])
    assert st == 403 and j["code"] == "forbidden"


def test_queue_get_is_byte_stable_and_read_only(stack):
    base, wd = stack["base"], stack["wd"]

    def fingerprint():
        h = hashlib.sha256()
        for root, dirs, files in os.walk(wd):
            dirs.sort()
            for fn in sorted(files):
                p = os.path.join(root, fn)
                h.update(p.encode("utf-8"))
                h.update(Path(p).read_bytes())
        return h.hexdigest()

    before = fingerprint()
    payloads = set()
    for _ in range(10):
        st, raw = _req(base, "/agent/operator/approval-queue", token=stack["toks"]["admin"])
        assert st == 200
        payloads.add(hashlib.sha256(raw).hexdigest())
    assert len(payloads) == 1
    assert fingerprint() == before


def test_projection_contains_no_raw_intake_paths_or_exceptions(stack):
    st, raw = _req(stack["base"], "/agent/operator/approval-queue", token=stack["toks"]["admin"])
    text = raw.decode("utf-8")
    for forbidden in (
        SAMPLE["recurring_task"], SAMPLE["escalation_contact"],  # raw intake
        stack["wd"].replace("\\", "\\\\"), stack["wd"].replace("\\", "/"),  # fs paths
        "Traceback", "Exception", "token", "password",
    ):
        assert forbidden not in text, forbidden
    st, raw = _req(
        stack["base"],
        "/agent/operator/orders/cust_a/ord_a/status",
        token=stack["toks"]["admin"],
    )
    text = raw.decode("utf-8")
    assert SAMPLE["recurring_task"] not in text and "Traceback" not in text


def test_pagination_is_deterministic(stack):
    base, tok = stack["base"], stack["toks"]["admin"]
    st, full = _jreq(base, "/agent/operator/approval-queue", token=tok)
    st, p1 = _jreq(base, "/agent/operator/approval-queue?limit=1&offset=0", token=tok)
    st, p2 = _jreq(base, "/agent/operator/approval-queue?limit=1&offset=1", token=tok)
    assert p1["limit"] == 1 and p1["total"] == full["total"]
    assert [p1["items"][0], p2["items"][0]] == full["items"][:2]
    # limit clamps: 0/None -> default, huge -> max
    st, big = _jreq(base, "/agent/operator/approval-queue?limit=99999", token=tok)
    assert big["limit"] == 200
    st, dflt = _jreq(base, "/agent/operator/approval-queue?limit=abc", token=tok)
    assert dflt["limit"] == 50


def test_admin_detail_shows_binding_of_latest_run(stack):
    base, tok = stack["base"], stack["toks"]["admin"]
    st, d = _jreq(base, "/agent/operator/orders/cust_a/ord_a/status", token=tok)
    assert st == 200 and d["schema"] == "agent_operator_order_status_v1"
    assert d["owner_id"] == "cust_a"
    cur = d["binding"]["current"]
    assert cur["run_id"] == d["queue_item"]["run_id"]
    assert len(cur["contract_sha256"]) == 64
    assert len(cur["outputs_manifest_sha256"]) == 64


def test_admin_approves_correct_customer_order_and_queue_moves(stack):
    base, toks, wd = stack["base"], stack["toks"], stack["wd"]

    st, before = _jreq(base, "/agent/operator/approval-queue", token=toks["admin"])
    st, j = _reviewed_approve(base, "cust_a", "ord_a", toks["admin"])
    assert st == 200 and j["approved"] is True and j["duplicate"] is False

    # approval landed in the CUSTOMER workdir, bound to the latest run
    ap_file = Path(wd, "users", "cust_a", ".aurion", "status", "agent_approvals.json")
    rec = json.loads(ap_file.read_text(encoding="utf-8"))["ord_a"]
    st, d = _jreq(base, "/agent/operator/orders/cust_a/ord_a/status", token=toks["admin"])
    assert rec["run_id"] == d["binding"]["current"]["run_id"]
    assert rec["approved_by"] == "admin"

    # duplicate approval with the same reviewed binding is idempotent:
    # no second audit record
    ap_bytes = ap_file.read_bytes()
    st, j = _reviewed_approve(base, "cust_a", "ord_a", toks["admin"])
    assert st == 200 and j["duplicate"] is True
    assert ap_file.read_bytes() == ap_bytes

    # queue reflects the transition: pending down, approved up
    st, after = _jreq(base, "/agent/operator/approval-queue", token=toks["admin"])
    assert after["counts"]["pending"] == before["counts"]["pending"] - 1
    assert after["counts"]["approved"] == before["counts"]["approved"] + 1
    item = next(i for i in after["items"] if i["order_id"] == "ord_a")
    assert item["approved"] is True and item["approvable"] is False
    assert item["next_action"] == "awaiting_payment"  # payment gates finalize, not approval


def test_malformed_customer_authority_yields_attention_item_not_approvable(stack):
    base, toks, wd = stack["base"], stack["toks"], stack["wd"]
    status_p = Path(wd, "users", "cust_b", ".aurion", "status", "agent_orders_status.json")
    original = status_p.read_bytes()
    try:
        status_p.write_bytes(b"{corrupt")
        st, q = _jreq(base, "/agent/operator/approval-queue", token=toks["admin"])
        assert st == 200  # queue still renders, fail-closed row instead of silence
        item = next(i for i in q["items"] if i["order_id"] == "ord_b")
        assert item["delivery_blocked_reason"] == "authority_attention_required"
        assert item["approvable"] is False and item["next_action"] == "investigate"
        # and the approval authority itself refuses too
        st, j = _jreq(base, "/agent/operator/orders/cust_b/ord_b/approve", "POST", {}, toks["admin"])
        assert st in (409, 500) and "Traceback" not in json.dumps(j)
    finally:
        status_p.write_bytes(original)


def test_origin_matrix_on_operator_approve_auth_on(stack):
    """A2.1 P0: untrusted browser origins are rejected before any resolution
    or write; missing Origin (CLI), same-origin and configured origins pass."""
    base, toks, wd = stack["base"], stack["toks"], stack["wd"]
    ap_file = Path(wd, "users", "cust_b", ".aurion", "status", "agent_approvals.json")
    ap_before = ap_file.read_bytes() if ap_file.is_file() else b""

    # evil Origin + valid ADMIN token -> 403 forbidden_origin, nothing written
    st, j = _jreq(base, "/agent/operator/orders/cust_b/ord_b/approve", "POST", {},
                  toks["admin"], origin="http://evil.example")
    assert st == 403 and j == {"status": "error", "code": "forbidden_origin"}
    assert (ap_file.read_bytes() if ap_file.is_file() else b"") == ap_before
    # response leaks nothing about owner/order (same body for a ghost order)
    st2, j2 = _jreq(base, "/agent/operator/orders/ghost/nope/approve", "POST", {},
                    toks["admin"], origin="http://evil.example")
    assert (st2, j2) == (st, j)

    # same-origin -> allowed (reaches the real authority, reviewed flow)
    host_origin = base  # http://127.0.0.1:<port>
    st, j = _reviewed_approve(base, "cust_b", "ord_b", toks["admin"], origin=host_origin)
    assert st == 200 and j.get("approved") is True, j

    # no Origin (CLI/server) -> allowed (idempotent duplicate here)
    st, j = _reviewed_approve(base, "cust_b", "ord_b", toks["admin"])
    assert st == 200 and j.get("duplicate") is True, j

    # configured allowlist origin -> allowed (default local allowlist)
    st, j = _reviewed_approve(base, "cust_b", "ord_b", toks["admin"],
                              origin="http://127.0.0.1:8080")
    assert st == 200, j


def test_origin_guard_holds_with_auth_off(tmp_path):
    """Auth OFF is exactly when CSRF matters most: a local operator's browser
    must not be usable by a hostile page to approve local orders."""
    wd = str(tmp_path)
    port = _free_port()
    threading.Thread(target=serve, args=(wd, "127.0.0.1", port), daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    assert _wait(base)
    st, j = _jreq(base, "/intake", "POST",
                  {"order_id": "loc_1", "product_id": "client_intake_agent_v1",
                   "options": {"business_name": "L"}})
    assert st == 200, j
    st, j = _jreq(base, "/agent/orders/loc_1/run", "POST", {"intake": SAMPLE})
    assert j.get("verdict") == "AGENT_RUN_PASS", j

    ap_file = Path(wd, ".aurion", "status", "agent_approvals.json")
    ap_before = ap_file.read_bytes() if ap_file.is_file() else b""
    st, j = _jreq(base, "/agent/operator/orders/local/loc_1/approve", "POST", {},
                  origin="http://evil.example")
    assert st == 403 and j["code"] == "forbidden_origin"
    assert (ap_file.read_bytes() if ap_file.is_file() else b"") == ap_before

    # same flow without Origin (local CLI) still works — reviewed approve
    st, j = _reviewed_approve(base, "local", "loc_1", "")
    assert st == 200 and j.get("approved") is True, j


def test_tenant_failure_surfaces_as_partial_projection(stack, monkeypatch):
    """A2.1 P1: an unreadable tenant never silently vanishes — the queue says
    partial=true with a safe attention entry and a raised blocked count."""
    import studio.operator.approval_queue_v1 as queue_mod

    base, toks, wd = stack["base"], stack["toks"], stack["wd"]
    broken_wd = os.path.normcase(os.path.realpath(os.path.join(wd, "users", "cust_b")))
    real = queue_mod._agent_order_ids

    def flaky(workdir):
        if os.path.normcase(os.path.realpath(workdir)) == broken_wd:
            raise OSError(13, "permission denied", workdir)
        return real(workdir)

    monkeypatch.setattr(queue_mod, "_agent_order_ids", flaky)
    st, q = _jreq(base, "/agent/operator/approval-queue", token=toks["admin"])
    assert st == 200 and q["partial"] is True
    assert q["tenant_attention_count"] == 1
    assert q["tenant_attention"] == [{"owner_id": "cust_b", "code": "tenant_unreadable"}]
    assert all(i["owner_id"] != "cust_b" for i in q["items"])
    text = json.dumps(q)
    assert "permission denied" not in text and wd.replace("\\", "\\\\") not in text
    monkeypatch.undo()
    st, q = _jreq(base, "/agent/operator/approval-queue", token=toks["admin"])
    assert q["partial"] is False and q["tenant_attention"] == []


def test_unreadable_registry_is_partial_not_500():
    """Direct projection: a corrupt user registry yields registry_unreadable,
    never an empty-but-'complete' queue."""
    from studio.operator.approval_queue_v1 import build_approval_queue

    with tempfile.TemporaryDirectory() as wd:
        os.makedirs(os.path.join(wd, "_auth"), exist_ok=True)
        Path(wd, "_auth", "users.json").write_text("{corrupt", encoding="utf-8")
        q = build_approval_queue(wd)
        assert q["partial"] is True
        assert q["tenant_attention"] == [{"owner_id": "", "code": "registry_unreadable"}]
        assert q["counts"]["blocked"] == 1 and q["items"] == []


def test_ai_mode_comes_from_stored_contract(stack):
    """A2.1 P1: ai_mode reflects the authoritative stored agent contract."""
    base, toks, wd = stack["base"], stack["toks"], stack["wd"]
    st, q = _jreq(base, "/agent/operator/approval-queue", token=toks["admin"])
    item = next(i for i in q["items"] if i["order_id"] == "ord_b")
    assert item["ai_mode"] == "deterministic_local"  # read from contract, not hardcoded

    contract_p = Path(wd, "users", "cust_b", "agent", "ord_b", "agent_contract.json")
    original = contract_p.read_bytes()
    try:
        # malformed contract -> unknown + not approvable + attention
        contract_p.write_bytes(b"{broken")
        st, q = _jreq(base, "/agent/operator/approval-queue", token=toks["admin"])
        item = next(i for i in q["items"] if i["order_id"] == "ord_b")
        assert item["ai_mode"] == "unknown"
        assert item["approvable"] is False
        assert item["delivery_blocked_reason"] == "authority_attention_required"
        assert item["next_action"] == "investigate"
        # raw contract content never leaks
        assert "broken" not in json.dumps(q)

        # unknown enum value -> same fail-closed treatment
        obj = json.loads(original.decode("utf-8"))
        obj["ai_mode"]["mode"] = "live_cloud_llm"
        contract_p.write_bytes(json.dumps(obj).encode("utf-8"))
        st, q = _jreq(base, "/agent/operator/approval-queue", token=toks["admin"])
        item = next(i for i in q["items"] if i["order_id"] == "ord_b")
        assert item["ai_mode"] == "unknown" and item["approvable"] is False
    finally:
        contract_p.write_bytes(original)


def test_review_packet_sections_and_safety(stack):
    """A2.2: the review packet carries everything a human must read — and
    nothing dangerous."""
    base, toks, wd = stack["base"], stack["toks"], stack["wd"]
    st, p = _review(base, "cust_b", "ord_b", toks["admin"])
    assert st == 200 and p["schema"] == "agent_operator_review_packet_v1"
    assert p["owner_id"] == "cust_b" and p["order_id"] == "ord_b"
    assert p["verdict"] == "AGENT_RUN_ESCALATED"
    assert len(p["contract_sha256"]) == 64 and len(p["outputs_manifest_sha256"]) == 64
    docs = p["documents"]
    assert "Scope Draft" in docs["scope"]
    assert "Client Reply Draft" in docs["client_reply_draft"]
    assert "- [ ]" in docs["project_checklist"]
    assert p["limitations"] and any("Never sends email" in x for x in p["limitations"])
    assert p["risk"]["level"] == "MEDIUM"
    assert "ambiguous_scope" in json.dumps(p["escalation"]) or p["missing_information"]["ambiguous_fields"]
    # safety: no raw intake DUMP (the reviewed drafts legitimately quote the
    # client's text, but the intake.json structure itself never appears),
    # no paths, tokens or exception text
    raw = json.dumps(p)
    assert '"recurring_task"' not in raw and '"escalation_contact"' not in raw
    assert wd.replace("\\", "\\\\") not in raw and wd.replace("\\", "/") not in raw
    assert "Traceback" not in raw and "password" not in raw and "token" not in raw


def test_review_packet_get_is_byte_stable_and_read_only(stack):
    base, toks, wd = stack["base"], stack["toks"], stack["wd"]

    def fingerprint():
        h = hashlib.sha256()
        for root, dirs, files in os.walk(wd):
            dirs.sort()
            for fn in sorted(files):
                p = os.path.join(root, fn)
                h.update(p.encode("utf-8"))
                h.update(Path(p).read_bytes())
        return h.hexdigest()

    before = fingerprint()
    payloads = set()
    for _ in range(10):
        st, raw = _req(base, "/agent/operator/orders/cust_b/ord_b/review", token=toks["admin"])
        assert st == 200
        payloads.add(hashlib.sha256(raw).hexdigest())
    assert len(payloads) == 1 and fingerprint() == before


def test_review_packet_authorization(stack):
    base, toks = stack["base"], stack["toks"]
    st, j = _review(base, "cust_b", "ord_b", toks["cust_a"])
    assert st == 403 and j["code"] == "forbidden"
    st, j = _review(base, "ghost", "ord_b", toks["admin"])
    assert st == 403 and j["code"] == "forbidden"
    st, _ = _req(base, "/agent/operator/orders/cust_b/ord_b/review")
    assert st == 401


@pytest.mark.parametrize(
    "damage,expected_code",
    [
        ("missing", "review_document_missing"),
        ("malformed_utf8", "review_document_malformed"),
        ("oversized", "review_document_oversized"),
    ],
)
def test_review_packet_fails_closed_on_bad_documents(stack, damage, expected_code):
    base, toks, wd = stack["base"], stack["toks"], stack["wd"]
    scope_p = Path(wd, "users", "cust_b", "agent", "ord_b", "outputs", "scope.md")
    original = scope_p.read_bytes()
    try:
        if damage == "missing":
            scope_p.unlink()
        elif damage == "malformed_utf8":
            scope_p.write_bytes(b"\xff\xfe invalid \xff")
        else:
            scope_p.write_bytes(b"x" * (20 * 1024 + 1))
        st, p = _review(base, "cust_b", "ord_b", toks["admin"])
        assert st == 200
        assert p["approvable"] is False
        assert expected_code in p["attention_codes"]
        assert p["documents"]["scope"] is None  # never silently truncated
    finally:
        scope_p.write_bytes(original)


def test_approval_requires_ack_and_binding(stack):
    base, toks, wd = stack["base"], stack["toks"], stack["wd"]
    url = "/agent/operator/orders/cust_b/ord_b/approve"
    ap_file = Path(wd, "users", "cust_b", ".aurion", "status", "agent_approvals.json")
    ap_before = ap_file.read_bytes() if ap_file.is_file() else b""

    st, j = _jreq(base, url, "POST", {}, toks["admin"])
    assert (st, j["code"]) == (409, "review_ack_required")
    st, j = _jreq(base, url, "POST", {"review_ack": True}, toks["admin"])
    assert (st, j["code"]) == (409, "review_binding_required")
    st, j = _jreq(base, url, "POST",
                  {"review_ack": True, "expected_run_id": "x"}, toks["admin"])
    assert (st, j["code"]) == (409, "review_binding_required")
    assert (ap_file.read_bytes() if ap_file.is_file() else b"") == ap_before


@pytest.mark.parametrize("stale_field", ["expected_run_id", "expected_contract_sha256", "expected_outputs_manifest_sha256"])
def test_stale_binding_is_rejected_byte_stable(stack, stale_field):
    """A2.2 TOCTOU guard: any drift between what the operator saw and what is
    on disk rejects with review_stale and changes nothing."""
    base, toks, wd = stack["base"], stack["toks"], stack["wd"]
    st, packet = _review(base, "cust_a", "ord_a", toks["admin"])
    assert st == 200
    body = _approve_body(packet)
    body[stale_field] = "0" * (16 if stale_field == "expected_run_id" else 64)

    tenant = Path(wd, "users", "cust_a", ".aurion", "status")
    before = {p.name: p.read_bytes() for p in tenant.glob("*.json")}
    st, j = _jreq(base, "/agent/operator/orders/cust_a/ord_a/approve", "POST", body, toks["admin"])
    assert (st, j["code"]) == (409, "review_stale")
    after = {p.name: p.read_bytes() for p in tenant.glob("*.json")}
    assert after == before  # no approval, no phase, no audit change


def test_concurrent_artifact_change_between_review_and_approve(stack):
    """Run B lands after the operator loaded run A's packet: the approve with
    A's binding must reject, and B is never approved by it."""
    base, toks, wd = stack["base"], stack["toks"], stack["wd"]
    tok_admin, tok_c = toks["admin"], toks["cust_b"]

    # fresh order for this scenario in cust_b's tenant
    st, j = _jreq(base, "/intake", "POST",
                  {"order_id": "ord_race", "product_id": "client_intake_agent_v1",
                   "options": {"business_name": "R"}}, tok_c)
    st, j = _jreq(base, "/agent/orders/ord_race/run", "POST", {"intake": SAMPLE}, tok_c)
    assert j.get("verdict") == "AGENT_RUN_PASS"

    st, packet_a = _review(base, "cust_b", "ord_race", tok_admin)
    run_a = packet_a["run_id"]

    # intake changes -> run B supersedes run A after the packet was loaded
    changed = dict(SAMPLE)
    changed["frequency"] = "daily, sometimes twice a day"
    st, j = _jreq(base, "/agent/orders/ord_race/run", "POST", {"intake": changed}, tok_c)
    assert j.get("verdict") == "AGENT_RUN_PASS" and j["run_id"] != run_a

    st, j = _jreq(base, "/agent/operator/orders/cust_b/ord_race/approve", "POST",
                  _approve_body(packet_a), tok_admin)
    assert (st, j["code"]) == (409, "review_stale")

    from studio.agents.order_phases_v1 import get_approval
    assert get_approval(str(Path(wd, "users", "cust_b")), "ord_race")["approved"] is False

    # fresh packet approves run B, bound to run B
    st, j = _reviewed_approve(base, "cust_b", "ord_race", tok_admin)
    assert st == 200 and j["approved"] is True
    ap = get_approval(str(Path(wd, "users", "cust_b")), "ord_race")
    assert ap["run_id"] != run_a


def test_evil_origin_still_blocks_before_review_flow(stack):
    base, toks = stack["base"], stack["toks"]
    st, packet = _review(base, "cust_a", "ord_a", toks["admin"])
    st, j = _jreq(base, "/agent/operator/orders/cust_a/ord_a/approve", "POST",
                  _approve_body(packet), toks["admin"], origin="http://evil.example")
    assert (st, j["code"]) == (403, "forbidden_origin")


def _fresh_agent_order(base, tok, oid, owner="cust_a", intake=None):
    st, j = _jreq(base, "/intake", "POST",
                  {"order_id": oid, "product_id": "client_intake_agent_v1",
                   "options": {"business_name": owner}}, tok)
    assert st == 200, j
    st, j = _jreq(base, f"/agent/orders/{oid}/run", "POST", {"intake": intake or SAMPLE}, tok)
    return j


@pytest.mark.parametrize(
    "damage,expect_code",
    [
        ("missing_scope", "review_not_approvable"),
        ("malformed_utf8", "review_not_approvable"),
        ("oversized", "review_not_approvable"),
        ("malformed_contract", "review_not_approvable"),
    ],
)
def test_server_rejects_non_approvable_even_with_valid_binding(stack, damage, expect_code):
    """A2.2.1 P0: the server rebuilds the packet under lock and refuses when
    it is not approvable — a client that supplies correct hashes but skips the
    (now unreadable) documents still cannot approve."""
    base, toks, wd = stack["base"], stack["toks"], stack["wd"]
    tok = toks["admin"]
    oid = f"srv_rej_{damage}"
    _fresh_agent_order(base, toks["cust_a"], oid)

    adir = Path(wd, "users", "cust_a", "agent", oid)
    targets = {
        "missing_scope": adir / "outputs" / "scope.md",
        "malformed_utf8": adir / "outputs" / "client_reply_draft.md",
        "oversized": adir / "outputs" / "project_checklist.md",
        "malformed_contract": adir / "agent_contract.json",
    }
    p = targets[damage]
    original = p.read_bytes()
    tenant = Path(wd, "users", "cust_a", ".aurion", "status")
    try:
        if damage == "missing_scope":
            p.unlink()
        elif damage == "malformed_utf8":
            p.write_bytes(b"\xff\xfe bad \xff")
        elif damage == "oversized":
            p.write_bytes(b"x" * (20 * 1024 + 1))
        else:
            p.write_bytes(b"{not json")
        # a FRESH packet reflects the damaged state: binding matches disk but
        # the packet is not approvable — the server must still refuse.
        st, packet = _review(base, "cust_a", oid, tok)
        assert st == 200 and packet["approvable"] is False
        body = _approve_body(packet)
        before = {f.name: f.read_bytes() for f in tenant.glob("*.json")}
        st, j = _jreq(base, f"/agent/operator/orders/cust_a/{oid}/approve", "POST", body, tok)
        assert (st, j["code"]) == (409, expect_code)
        # byte-stable: no approval / phase / audit change
        assert {f.name: f.read_bytes() for f in tenant.glob("*.json")} == before
    finally:
        p.write_bytes(original)


def test_review_response_under_64kb_with_large_documents(stack):
    """A2.2.1 P1: several large documents -> the actual HTTP review response
    stays within MAX_PACKET_BYTES and the packet is not approvable."""
    from studio.operator.review_packet_v1 import MAX_PACKET_BYTES

    base, toks, wd = stack["base"], stack["toks"], stack["wd"]
    _fresh_agent_order(base, toks["cust_a"], "big_docs")
    adir = Path(wd, "users", "cust_a", "agent", "big_docs")
    # Each raw document stays within the 20 KB per-doc limit, but the content
    # is all quote characters, which each escape to two bytes in JSON — so the
    # serialized packet blows past the 64 KB budget (exactly the pretty-vs-raw
    # gap the budget must be enforced against).
    for name in ("scope.md", "client_reply_draft.md", "project_checklist.md"):
        (adir / "outputs" / name).write_bytes(b'"' * (19 * 1024))
    st, raw = _req(base, "/agent/operator/orders/cust_a/big_docs/review", token=toks["admin"])
    assert st == 200
    assert len(raw) <= MAX_PACKET_BYTES, len(raw)
    p = json.loads(raw.decode("utf-8"))
    assert p["approvable"] is False
    assert "review_packet_oversized" in p["attention_codes"]
    assert p["documents"] == {"scope": None, "client_reply_draft": None, "project_checklist": None}
    # binding identity preserved even when content is dropped
    assert len(p["run_id"]) == 16 and len(p["contract_sha256"]) == 64


def test_legacy_approve_cannot_bypass_review(stack):
    """A2.2.1 P0: the legacy per-order approve is not a bypass — it enforces
    the same reviewed-approval contract."""
    base, toks = stack["base"], stack["toks"]
    _fresh_agent_order(base, toks["cust_a"], "legacy_x")
    tok = toks["cust_a"]  # cust_a is the owner of this order via their workdir
    # NOTE: legacy approve requires admin when auth is ON, so an owner customer
    # is refused before review; but even the correct actor must supply review.
    st, j = _jreq(base, "/agent/orders/legacy_x/approve", "POST", {}, tok)
    assert st == 403  # non-admin

    # an admin acting on their OWN workdir order still cannot approve without review
    st, j = _jreq(base, "/intake", "POST",
                  {"order_id": "admin_own", "product_id": "client_intake_agent_v1",
                   "options": {"business_name": "adm"}}, toks["admin"])
    st, j = _jreq(base, "/agent/orders/admin_own/run", "POST", {"intake": SAMPLE}, toks["admin"])
    st, j = _jreq(base, "/agent/orders/admin_own/approve", "POST", {}, toks["admin"])
    assert (st, j["code"]) == (409, "review_ack_required")
    st, j = _jreq(base, "/agent/orders/admin_own/approve", "POST",
                  {"review_ack": True}, toks["admin"])
    assert (st, j["code"]) == (409, "review_binding_required")


def test_auth_off_legacy_approve_also_requires_review(tmp_path):
    wd = str(tmp_path)
    port = _free_port()
    threading.Thread(target=serve, args=(wd, "127.0.0.1", port), daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    assert _wait(base)
    st, j = _jreq(base, "/intake", "POST",
                  {"order_id": "loc_r", "product_id": "client_intake_agent_v1",
                   "options": {"business_name": "L"}})
    st, j = _jreq(base, "/agent/orders/loc_r/run", "POST", {"intake": SAMPLE})
    assert j.get("verdict") == "AGENT_RUN_PASS"

    ap_file = Path(wd, ".aurion", "status", "agent_approvals.json")
    before = ap_file.read_bytes() if ap_file.is_file() else b""
    st, j = _jreq(base, "/agent/orders/loc_r/approve", "POST", {})  # no review
    assert (st, j["code"]) == (409, "review_ack_required")
    assert (ap_file.read_bytes() if ap_file.is_file() else b"") == before

    # the reviewed flow (operator route provides the binding) succeeds
    st, packet = _jreq(base, "/agent/operator/orders/local/loc_r/review")
    assert st == 200
    st, j = _jreq(base, "/agent/orders/loc_r/approve", "POST", _approve_body(packet))
    assert st == 200 and j["approved"] is True


def test_packet_snapshot_not_mixed_across_concurrent_run(stack):
    """A2.2.1 P0: build_review_packet is a consistent snapshot under a
    concurrent superseding run — it never raises, never returns a torn packet
    (approvable with a partial binding), and the binding it reports is
    internally consistent with the documents captured in the SAME locked
    instant (verified by recomputing the binding under lock and matching)."""
    import threading as _t

    from studio.agents.artifact_binding_v1 import compute_artifact_binding
    from studio.operator.review_packet_v1 import build_review_packet
    from studio.persistence.locks_v1 import workdir_lock

    base, toks, wd = stack["base"], stack["toks"], stack["wd"]
    _fresh_agent_order(base, toks["cust_a"], "snap")
    cust_wd = str(Path(wd, "users", "cust_a"))
    stop = _t.Event()
    errors = []

    def churn():
        i = 0
        while not stop.is_set() and i < 40:
            i += 1
            intake = dict(SAMPLE)
            intake["frequency"] = f"variant {i}"
            from studio.agents.order_phases_v1 import start_revision
            start_revision(cust_wd, "snap")
            _jreq(base, "/agent/orders/snap/run", "POST", {"intake": intake}, toks["cust_a"])

    def reader():
        try:
            for _ in range(60):
                # Recompute the binding for the SAME packet under the same lock:
                # if build_review_packet tore (binding from run B, documents
                # from run A), the packet binding would not match the binding
                # of the packet's own consistent instant.
                with workdir_lock(cust_wd):
                    pk = build_review_packet(base, "cust_a", cust_wd, "snap")
                    live = compute_artifact_binding(cust_wd, "snap")
                for k in ("run_id", "contract_sha256", "outputs_manifest_sha256"):
                    if str(pk.get(k) or "") != str(live.get(k) or ""):
                        errors.append(("torn", k, pk.get(k), live.get(k)))
                # never approvable with a partial binding
                if pk.get("approvable") and not (pk["run_id"] and pk["contract_sha256"] and pk["outputs_manifest_sha256"]):
                    errors.append(("partial_binding_approvable", pk))
        except Exception as e:  # noqa: BLE001 - surface any snapshot tearing
            errors.append(str(e))

    tw = _t.Thread(target=churn)
    tr = _t.Thread(target=reader)
    tw.start(); tr.start()
    tr.join(); stop.set(); tw.join()
    assert errors == [], errors[:3]


def test_customer_orders_page_stays_customer_scoped(stack):
    # the customer-facing status endpoint still works for the owner and the
    # operator routes are the only cross-tenant surface
    base, toks = stack["base"], stack["toks"]
    st, j = _jreq(base, "/agent/orders/ord_b/status", token=toks["cust_b"])
    assert st == 200 and j["order_id"] == "ord_b"
    st, j = _jreq(base, "/agent/orders/ord_b/status", token=toks["cust_a"])
    assert st == 403
