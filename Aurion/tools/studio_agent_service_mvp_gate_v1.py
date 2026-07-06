"""Studio Agent Service MVP gate (A1 vertical slice + A1.1 authority hardening).

Runs the REAL production path on a fresh workdir over HTTP:

  intake -> run (discovery -> risk -> contract -> validation) -> human
  approval (BOUND to run + contract + outputs) -> payment -> POST finalize
  (build + verify + DELIVERY_READY) -> GET bundle (pure read) ->
  manifest/SHA verification -> customer projection -> byte-stable idempotent
  download -> explicit DOWNLOADED acknowledgement

plus the mandatory negative scenarios (blocked input, ambiguous scope,
HIGH-risk autonomy, duplicate run, delivery before approval, foreign
customer 403, Zip-Slip filename, corrupted manifest, no internal exception
text in customer responses) and the A1.1 authority scenarios (approval bound
to the exact run, revision invalidates approval, concurrent runs execute
exactly once, crash recovery, /auth/register contract, finalize/GET split,
stale implementation version cannot reuse a cached run).

No mocks, no fixture injection: every step goes through studio.http_api
routes or the same modules the server uses.

Run from repo root:
  python -m tools.studio_agent_service_mvp_gate_v1

Final verdict on success: STUDIO_AGENT_SERVICE_MVP_HARDENED_PASS
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import socket
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from aurion_core.path_policy import guard_repo_write

REPO_ROOT = Path(__file__).resolve().parents[1]

CHECKS: list[Tuple[str, bool, str]] = []
_ERROR_BODIES: list[str] = []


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


def _req(url: str, method: str = "GET", body: Optional[dict] = None, token: str = "") -> Tuple[int, bytes, str]:
    data = (json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")
            if body is not None else None)
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return int(resp.status), resp.read(), str(resp.headers.get("Content-Type") or "")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            _ERROR_BODIES.append(raw.decode("utf-8", errors="replace"))
        except (ValueError, TypeError):
            pass
        return int(e.code), raw, str(e.headers.get("Content-Type") or "")


def _jreq(url: str, method: str = "GET", body: Optional[dict] = None, token: str = "") -> Tuple[int, Dict[str, Any]]:
    st, raw, _ = _req(url, method, body, token)
    try:
        obj = json.loads(raw.decode("utf-8"))
        return st, obj if isinstance(obj, dict) else {}
    except (ValueError, UnicodeDecodeError):
        return st, {}


def _reviewed_approve(base: str, oid: str, *, owner: str = "local", token: str = ""):
    """A2.2.1: legacy per-order approve now enforces the reviewed-approval
    contract. Fetch the current review packet (operator route) and echo its
    exact binding back to the legacy approve endpoint."""
    st, packet = _jreq(f"{base}/agent/operator/orders/{owner}/{oid}/review", "GET", None, token)
    if st != 200:
        return st, packet
    body = {
        "review_ack": True,
        "expected_run_id": packet.get("run_id"),
        "expected_contract_sha256": packet.get("contract_sha256"),
        "expected_outputs_manifest_sha256": packet.get("outputs_manifest_sha256"),
    }
    return _jreq(f"{base}/agent/orders/{oid}/approve", "POST", body, token)


def _wait_health(base: str, tries: int = 50) -> bool:
    for _ in range(tries):
        try:
            st, _, _ = _req(f"{base}/health")
            if st == 200:
                return True
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(0.1)
    return False


def _sample_intake() -> Dict[str, Any]:
    p = REPO_ROOT / "studio" / "templates" / "client_intake_agent_v1" / "sample_input.json"
    return json.loads(p.read_text(encoding="utf-8"))


def _run_log_lines(workdir: str) -> list[str]:
    p = os.path.join(workdir, ".aurion", "logs", "agent_runs.jsonl")
    if not os.path.isfile(p):
        return []
    return [ln for ln in io.open(p, encoding="utf-8").read().splitlines() if ln.strip()]


def main() -> int:
    CHECKS.clear()
    _ERROR_BODIES.clear()
    from studio.contracts.agent_contract_v1 import rendered_schema_json, validate_agent_contract
    from studio.delivery.agent_delivery_bundle_v1 import verify_agent_delivery_bundle
    from studio.http_api import serve

    sample = _sample_intake()

    # ---- schema SSOT no-drift -------------------------------------------
    schema_path = REPO_ROOT / "studio" / "schemas" / "agent_contract_v1.json"
    _check(
        "schema_no_drift",
        schema_path.is_file() and schema_path.read_text(encoding="utf-8") == rendered_schema_json(),
    )

    # ---- contract policy: HIGH + fully_autonomous rejected ---------------
    tpl_contract = json.loads(
        (REPO_ROOT / "studio" / "templates" / "client_intake_agent_v1" / "agent_contract.json").read_text(encoding="utf-8")
    )
    _check("template_contract_valid", validate_agent_contract(tpl_contract)["ok"])
    bad = dict(tpl_contract)
    bad["risk_level"] = "HIGH"
    bad["allowed_mode"] = "fully_autonomous"
    v = validate_agent_contract(bad)
    _check(
        "high_risk_autonomy_rejected",
        (not v["ok"]) and ("high_risk_autonomy_forbidden" in v["reason_codes"]),
        str(v),
    )

    # ---- anonymous production flow on a fresh workdir --------------------
    with tempfile.TemporaryDirectory() as wd:
        guard_repo_write(Path(wd))
        port = _free_port()
        threading.Thread(target=serve, args=(wd, "127.0.0.1", port), daemon=True).start()
        base = f"http://127.0.0.1:{port}"
        _check("server_up", _wait_health(base))

        oid = "gate_agent_order"
        st, j = _jreq(f"{base}/intake", "POST", {
            "order_id": oid,
            "product_id": "client_intake_agent_v1",
            "options": {"business_name": "Gate Co"},
        })
        _check("order_created_via_production_intake", st == 200 and j.get("status") == "ok", str(j)[:200])

        # delivery before any run -> reject (finalize gate + read-only GET)
        st, j = _jreq(f"{base}/agent/orders/{oid}/finalize", "POST", {})
        _check("finalize_rejected_without_run", st == 409 and j.get("code") == "run_required", str(j))
        st, j = _jreq(f"{base}/agent/orders/{oid}/bundle")
        _check("bundle_get_rejected_without_finalize", st == 409 and j.get("code") == "not_finalized", str(j))

        # run (discovery + risk + contract + validation)
        st, j = _jreq(f"{base}/agent/orders/{oid}/run", "POST", {"intake": sample})
        run_id = str(j.get("run_id") or "")
        _check("run_pass", st == 200 and j.get("verdict") == "AGENT_RUN_PASS" and run_id, str(j)[:300])

        # workdir artifacts created by the production path
        adir = os.path.join(wd, "agent", oid)
        for rel in ("discovery.json", "risk_report.json", "agent_contract.json",
                    "outputs/scope.md", "outputs/project_checklist.md",
                    "outputs/client_reply_draft.md", "outputs/escalation_decision.json"):
            _check(f"artifact_{rel.replace('/', '_')}", os.path.isfile(os.path.join(adir, rel)))

        contract_obj = json.loads(io.open(os.path.join(adir, "agent_contract.json"), encoding="utf-8").read())
        _check("order_contract_valid", validate_agent_contract(contract_obj)["ok"])

        # duplicate run -> idempotent, no second log record, no new outputs
        lines_before = _run_log_lines(wd)
        st, j2 = _jreq(f"{base}/agent/orders/{oid}/run", "POST", {"intake": sample})
        lines_after = _run_log_lines(wd)
        _check(
            "duplicate_run_idempotent",
            st == 200 and j2.get("duplicate") is True and j2.get("run_id") == run_id
            and len(lines_before) == len(lines_after) == 1,
            f"lines {len(lines_before)}->{len(lines_after)} {str(j2)[:200]}",
        )

        # delivery before approval -> reject
        st, j = _jreq(f"{base}/agent/orders/{oid}/finalize", "POST", {})
        _check("finalize_rejected_before_approval", st == 409 and j.get("code") == "approval_required", str(j))

        # legacy approve now requires the reviewed-approval contract
        st, j = _jreq(f"{base}/agent/orders/{oid}/approve", "POST", {})
        _check("legacy_approve_requires_review", st == 409 and j.get("code") == "review_ack_required", str(j))
        # human approval via production endpoint (reviewed)
        st, j = _reviewed_approve(base, oid)
        _check("human_approval_recorded", st == 200 and j.get("approved") is True, str(j))
        st, j = _reviewed_approve(base, oid)
        _check("approval_idempotent", st == 200 and j.get("duplicate") is True, str(j))

        # payment gate before delivery (on the explicit finalize path)
        st, j = _jreq(f"{base}/agent/orders/{oid}/finalize", "POST", {})
        _check("finalize_rejected_unpaid", st == 402 and j.get("code") == "payment_required", str(j))
        st, j = _jreq(f"{base}/pay", "POST", {"order_id": oid, "adapter": "local_marker", "payload": {}})
        _check("payment_via_production_pay", st == 200 and j.get("status") == "ok", str(j)[:200])

        # explicit finalize builds + verifies + reaches DELIVERY_READY
        st, j = _jreq(f"{base}/agent/orders/{oid}/finalize", "POST", {})
        _check("finalize_builds_and_verifies", st == 200 and j.get("status") == "ok" and j.get("bundle_sha256"), str(j)[:200])
        st, j2 = _jreq(f"{base}/agent/orders/{oid}/finalize", "POST", {})
        _check("finalize_idempotent", st == 200 and j2.get("duplicate") is True and j2.get("bundle_sha256") == j.get("bundle_sha256"), str(j2)[:200])

        # delivery bundle download + manifest/SHA verification
        st, raw, ct = _req(f"{base}/agent/orders/{oid}/bundle")
        _check("bundle_downloaded", st == 200 and ct.startswith("application/zip") and len(raw) > 0)
        zip_path = os.path.join(wd, "exports", f"agent_bundle_{oid}.zip")
        _check("bundle_on_disk", os.path.isfile(zip_path))
        ver = verify_agent_delivery_bundle(zip_path)
        _check("bundle_verifies_independently", ver.get("ok") is True, str(ver))

        with zipfile.ZipFile(zip_path) as z:
            names = set(z.namelist())
            manifest = json.loads(z.read("manifest.json").decode("utf-8"))
            listed = {i["path"]: i["sha256"] for i in manifest["files"]}
            sha_ok = all(hashlib.sha256(z.read(p)).hexdigest() == h for p, h in listed.items())
        expected_files = {
            "agent_contract.json", "scope.md", "setup_guide.md", "runbook.md",
            "known_limitations.md", "monitoring_template.md", "sample_input.json",
            "expected_output.json", "test_cases.json", "run_evidence.json",
            "manifest.json", "ai_mode.json",
            # customer-facing outputs shipped in the bundle
            "customer_outputs/scope.md", "customer_outputs/project_checklist.md",
            "customer_outputs/client_reply_draft.md", "customer_outputs/missing_information.json",
            "customer_outputs/escalation_decision.json", "customer_outputs/approval_state.json",
        }
        _check("bundle_contains_required_files", names == expected_files, str(sorted(names)))
        _check("manifest_sha256_all_match", sha_ok)

        # GET bundle is a PURE READ: 10x byte-identical response AND a
        # byte-identical workdir (no phase writes, no lifecycle writes, no
        # rebuilds on read).
        def _workdir_fingerprint() -> str:
            h = hashlib.sha256()
            for root, dirs, files in os.walk(wd):
                dirs.sort()
                for fn in sorted(files):
                    p = os.path.join(root, fn)
                    h.update(p.encode("utf-8"))
                    try:
                        h.update(Path(p).read_bytes())
                    except OSError:
                        h.update(b"?")
            return h.hexdigest()

        fp_before = _workdir_fingerprint()
        payloads = set()
        statuses = set()
        for _ in range(10):
            st2, raw2, _ = _req(f"{base}/agent/orders/{oid}/bundle")
            statuses.add(st2)
            payloads.add(hashlib.sha256(raw2).hexdigest())
        fp_after = _workdir_fingerprint()
        _check("download_byte_stable_10x", statuses == {200} and len(payloads) == 1
               and payloads == {hashlib.sha256(raw).hexdigest()})
        _check("bundle_get_is_read_only", fp_before == fp_after)

        # DOWNLOADED is an explicit audit acknowledgement, not a side effect of GET.
        st, j = _jreq(f"{base}/agent/orders/{oid}/downloaded", "POST", {})
        stages = json.loads(Path(wd, ".aurion", "status", "orders_status.json").read_text(encoding="utf-8"))
        _check("downloaded_ack_marks_stage", st == 200 and stages.get(oid, {}).get("stage") == "DOWNLOADED", str(stages))

        # customer projection (UI/API surface)
        st, j = _jreq(f"{base}/agent/orders/{oid}/status")
        _check(
            "customer_projection_ok",
            st == 200 and j.get("delivery_ready") is True
            and j.get("workflow_phase") == "DELIVERY_READY"
            and (j.get("last_run") or {}).get("verdict") == "AGENT_RUN_PASS"
            and (j.get("approval") or {}).get("approved") is True,
            str(j)[:300],
        )
        st_b, j_b = _jreq(f"{base}/agent/orders/{oid}/status")
        _check("projection_read_stable", st_b == 200 and j_b == j)

        # negative: missing input -> AGENT_RUN_BLOCKED_INPUT
        st, _ = _jreq(f"{base}/intake", "POST", {"order_id": "gate_missing", "product_id": "client_intake_agent_v1",
                                                 "options": {"business_name": "Gate Co"}})
        bad_in = dict(sample)
        bad_in["desired_output"] = ""
        bad_in.pop("escalation_contact", None)
        st, j = _jreq(f"{base}/agent/orders/gate_missing/run", "POST", {"intake": bad_in})
        _check(
            "missing_input_blocked",
            st == 200 and j.get("verdict") == "AGENT_RUN_BLOCKED_INPUT" and len(j.get("open_questions") or []) >= 2,
            str(j)[:300],
        )

        # negative: ambiguous scope -> AGENT_RUN_ESCALATED
        st, _ = _jreq(f"{base}/intake", "POST", {"order_id": "gate_ambiguous", "product_id": "client_intake_agent_v1",
                                                 "options": {"business_name": "Gate Co"}})
        amb = dict(sample)
        amb["desired_output"] = "anything"
        st, j = _jreq(f"{base}/agent/orders/gate_ambiguous/run", "POST", {"intake": amb})
        _check("ambiguous_scope_escalated", st == 200 and j.get("verdict") == "AGENT_RUN_ESCALATED", str(j)[:200])

        # negative: HIGH risk + autonomous mode blocked
        st, _ = _jreq(f"{base}/intake", "POST", {"order_id": "gate_high", "product_id": "client_intake_agent_v1",
                                                 "options": {"business_name": "Gate Co"}})
        hi = dict(sample)
        hi["recurring_task"] = "Automatically issue refund payments from our bank account to clients"
        st, j = _jreq(f"{base}/agent/orders/gate_high/run", "POST", {"intake": hi, "requested_mode": "fully_autonomous"})
        risk_report = json.loads(io.open(os.path.join(wd, "agent", "gate_high", "risk_report.json"), encoding="utf-8").read())
        hi_contract = json.loads(io.open(os.path.join(wd, "agent", "gate_high", "agent_contract.json"), encoding="utf-8").read())
        _check(
            "high_risk_autonomous_blocked",
            st == 200 and j.get("verdict") == "AGENT_RUN_ESCALATED"
            and risk_report.get("blocked") is True and risk_report.get("risk_level") == "HIGH"
            and hi_contract.get("allowed_mode") == "human_review_required",
            str(j)[:200],
        )

        # negative: invalid body -> stable code, no exception text
        # (this order is already approved+delivered, so a fresh run may also
        # be answered with 409 revision_required — all are stable codes)
        st, raw, _ = _req(f"{base}/agent/orders/{oid}/run", "POST", None)
        _check("empty_body_safe", st in (200, 400, 409))

        # path traversal / Zip Slip: crafted evil zips must fail verification
        evil1 = os.path.join(wd, "evil1.zip")
        with zipfile.ZipFile(evil1, "w") as z:
            z.writestr("../../escape.txt", b"evil")
            z.writestr("manifest.json", b"{}")
        _check("zip_slip_rejected", verify_agent_delivery_bundle(evil1).get("code") == "unsafe_archive_path")

        evil2 = os.path.join(wd, "evil2.zip")
        with zipfile.ZipFile(zip_path) as src, zipfile.ZipFile(evil2, "w") as dst:
            for n in src.namelist():
                data = src.read(n)
                if n == "scope.md":
                    data = data + b"\ntampered\n"
                dst.writestr(n, data)
        _check("corrupted_manifest_fails", verify_agent_delivery_bundle(evil2).get("code") == "hash_mismatch")

        evil3 = os.path.join(wd, "evil3.zip")
        with zipfile.ZipFile(zip_path) as src, zipfile.ZipFile(evil3, "w") as dst:
            for n in src.namelist():
                if n == "manifest.json":
                    dst.writestr(n, b"not-json{{{")
                else:
                    dst.writestr(n, src.read(n))
        _check("broken_manifest_fails_closed", verify_agent_delivery_bundle(evil3).get("code") == "manifest_invalid")

        # ---- A1.1: approval is bound to the exact run/artifacts -----------
        from studio.agents.client_intake_agent_v1 import compute_run_id, run_client_intake_agent
        from studio.monitoring.agent_run_log_v1 import claim_run, is_run_recorded, read_run_marker, run_log_path

        ob = "gate_bind"
        st, _ = _jreq(f"{base}/intake", "POST", {"order_id": ob, "product_id": "client_intake_agent_v1",
                                                 "options": {"business_name": "Bind Co"}})
        st, jb = _jreq(f"{base}/agent/orders/{ob}/run", "POST", {"intake": sample})
        run_a = str(jb.get("run_id") or "")
        st, j = _reviewed_approve(base, ob)
        _check("bind_approved", st == 200 and j.get("approved") is True, str(j))
        st, j = _jreq(f"{base}/pay", "POST", {"order_id": ob, "adapter": "local_marker", "payload": {}})

        # tampering with an approved output breaks the binding -> no delivery
        scope_p = Path(wd, "agent", ob, "outputs", "scope.md")
        original_scope = scope_p.read_bytes()
        scope_p.write_bytes(original_scope + b"tampered\n")
        st, j = _jreq(f"{base}/agent/orders/{ob}/finalize", "POST", {})
        _check("approval_bound_to_outputs", st == 409 and j.get("code") == "approval_required", str(j))
        scope_p.write_bytes(original_scope)
        st, j = _jreq(f"{base}/agent/orders/{ob}/finalize", "POST", {})
        _check("binding_restored_delivers", st == 200 and j.get("status") == "ok", str(j)[:200])

        # a changed intake after approval requires an explicit revision
        changed = dict(sample)
        changed["recurring_task"] = "Different task B entirely: sort supplier invoices weekly"
        st, j = _jreq(f"{base}/agent/orders/{ob}/run", "POST", {"intake": changed})
        _check("run_after_approval_needs_revision", st == 409 and j.get("code") == "revision_required", str(j))

        # revision invalidates the approval and reopens the workflow
        st, j = _jreq(f"{base}/agent/orders/{ob}/revise", "POST", {})
        _check("revision_started", st == 200 and j.get("revision") == 1, str(j))
        st, j = _jreq(f"{base}/agent/orders/{ob}/status")
        _check(
            "revision_voided_approval",
            st == 200 and (j.get("approval") or {}).get("approved") is False
            and j.get("workflow_phase") == "INTAKE_RECEIVED" and j.get("revision") == 1,
            str(j)[:300],
        )
        st, jb2 = _jreq(f"{base}/agent/orders/{ob}/run", "POST", {"intake": changed})
        run_b = str(jb2.get("run_id") or "")
        _check("revision_run_b_pass", st == 200 and jb2.get("verdict") == "AGENT_RUN_PASS" and run_b != run_a, str(jb2)[:200])
        st, j = _jreq(f"{base}/agent/orders/{ob}/finalize", "POST", {})
        _check("run_b_needs_own_approval", st == 409 and j.get("code") == "approval_required", str(j))
        st, j = _reviewed_approve(base, ob)
        st, j = _jreq(f"{base}/agent/orders/{ob}/finalize", "POST", {})
        _check("run_b_approved_delivers", st == 200 and j.get("status") == "ok", str(j)[:200])
        with zipfile.ZipFile(Path(wd, "exports", f"agent_bundle_{ob}.zip")) as z:
            evidence = json.loads(z.read("run_evidence.json").decode("utf-8"))
        _check(
            "delivered_evidence_bound_to_run_b",
            evidence["run"]["run_id"] == run_b and evidence["approval"]["run_id"] == run_b
            and run_a not in json.dumps(evidence, sort_keys=True, ensure_ascii=False),
            str(evidence)[:200],
        )

        # ---- A1.1: concurrent runs execute exactly once --------------------
        # (The HTTP server serializes requests by design — one server per
        # workdir — so thread-level concurrency is exercised on the same
        # production runner the handler calls.)
        oc = "gate_conc"
        st, _ = _jreq(f"{base}/intake", "POST", {"order_id": oc, "product_id": "client_intake_agent_v1",
                                                 "options": {"business_name": "Conc Co"}})
        conc_results: list = []
        conc_lock = threading.Lock()

        def _conc_worker():
            r = run_client_intake_agent(wd, oc, sample)
            with conc_lock:
                conc_results.append(r)

        threads = [threading.Thread(target=_conc_worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        committed = [r for r in conc_results if r.get("duplicate") is False]
        log_lines_conc = [
            ln for ln in Path(run_log_path(wd)).read_text(encoding="utf-8").splitlines()
            if ln.strip() and json.loads(ln).get("order_id") == oc
        ]
        _check(
            "concurrent_run_exactly_once",
            len(committed) == 1 and committed[0]["verdict"] == "AGENT_RUN_PASS" and len(log_lines_conc) == 1,
            f"committed={len(committed)} log={len(log_lines_conc)}",
        )

        # ---- A1.1: crash recovery (stale CLAIMED marker without a result) --
        orc = "gate_recover"
        st, _ = _jreq(f"{base}/intake", "POST", {"order_id": orc, "product_id": "client_intake_agent_v1",
                                                 "options": {"business_name": "Rec Co"}})
        rid_rc = compute_run_id(orc, sample, revision=0)
        _check("crash_debris_planted", claim_run(wd, rid_rc) is True)
        st, j = _jreq(f"{base}/agent/orders/{orc}/run", "POST", {"intake": sample})
        marker_rc = read_run_marker(wd, rid_rc)
        _check(
            "crash_recovery_executes_once",
            st == 200 and j.get("verdict") == "AGENT_RUN_PASS" and j.get("duplicate") is False
            and marker_rc is not None and marker_rc["state"] == "COMMITTED" and marker_rc["attempt"] == 2,
            f"{str(j)[:150]} marker={marker_rc}",
        )
        st, j = _jreq(f"{base}/agent/orders/{orc}/run", "POST", {"intake": sample})
        _check("post_recovery_idempotent", st == 200 and j.get("duplicate") is True, str(j)[:150])

        # ---- A1.1: a stale implementation/contract version cannot reuse a run
        rid_current = compute_run_id(orc, sample, revision=0)
        rid_old_impl = compute_run_id(orc, sample, revision=0, impl_version=1)
        rid_old_contract = compute_run_id(orc, sample, revision=0, contract_version=0)
        _check(
            "stale_version_cannot_reuse_run",
            rid_old_impl != rid_current and rid_old_contract != rid_current
            and is_run_recorded(wd, rid_current) and not is_run_recorded(wd, rid_old_impl)
            and not is_run_recorded(wd, rid_old_contract),
            f"cur={rid_current} old_impl={rid_old_impl}",
        )

    # ---- A1.1: /auth/register contract (authority = studio.auth) ----------
    with tempfile.TemporaryDirectory() as wd:
        guard_repo_write(Path(wd))
        os.makedirs(os.path.join(wd, "_auth"), exist_ok=True)
        Path(wd, "_auth", "users.json").write_text('{"users": {}}', encoding="utf-8")
        Path(wd, "_auth", "invite_code.txt").write_text("GATE-INVITE\n", encoding="utf-8")
        port = _free_port()
        threading.Thread(target=serve, args=(wd, "127.0.0.1", port), daemon=True).start()
        base = f"http://127.0.0.1:{port}"
        _check("register_server_up", _wait_health(base))

        st, j = _jreq(f"{base}/auth/register", "POST", {"user_id": "boss", "password": "pw"})
        _check(
            "register_bootstrap_admin",
            st == 200 and j.get("status") == "ok" and (j.get("user") or {}).get("roles") == ["admin", "user"]
            and bool(j.get("token")),
            str(j)[:200],
        )
        st, j = _jreq(f"{base}/auth/register", "POST", {"user_id": "second", "password": "pw"})
        _check("register_requires_invite", st == 403 and j.get("reason") == "invalid_invite_code", str(j))
        st, j = _jreq(f"{base}/auth/register", "POST", {"user_id": "second", "password": "pw", "invite_code": "GATE-INVITE"})
        _check("register_with_invite_user_role", st == 200 and (j.get("user") or {}).get("roles") == ["user"], str(j))
        st, j = _jreq(f"{base}/auth/register", "POST", {"user_id": "second", "password": "pw", "invite_code": "GATE-INVITE"})
        _check("register_duplicate_stable_400", st == 400 and j.get("reason") == "user_exists", str(j))

    # ---- authorization scenario (auth enabled, per-user isolation) --------
    with tempfile.TemporaryDirectory() as wd:
        guard_repo_write(Path(wd))
        # Enable auth via the production auth store, then use production /auth/login.
        from studio.auth import create_user

        create_user(wd, "owner_user", "pw_owner", roles=["admin", "user"])
        create_user(wd, "other_user", "pw_other", roles=["user"])

        port = _free_port()
        threading.Thread(target=serve, args=(wd, "127.0.0.1", port), daemon=True).start()
        base = f"http://127.0.0.1:{port}"
        _check("auth_server_up", _wait_health(base))

        st, j = _jreq(f"{base}/auth/login", "POST", {"user_id": "owner_user", "password": "pw_owner"})
        tok_owner = str(j.get("token") or "")
        st2, j2 = _jreq(f"{base}/auth/login", "POST", {"user_id": "other_user", "password": "pw_other"})
        tok_other = str(j2.get("token") or "")
        _check("auth_login_ok", bool(tok_owner) and bool(tok_other))

        oid = "gate_auth_order"
        st, j = _jreq(f"{base}/intake", "POST", {"order_id": oid, "product_id": "client_intake_agent_v1",
                                                 "options": {"business_name": "Auth Co"}}, token=tok_owner)
        _check("auth_order_created", st == 200 and j.get("status") == "ok", str(j)[:200])
        st, j = _jreq(f"{base}/agent/orders/{oid}/run", "POST", {"intake": sample}, token=tok_owner)
        _check("auth_owner_run_pass", st == 200 and j.get("verdict") == "AGENT_RUN_PASS", str(j)[:200])

        # foreign customer/order -> 403 (existence not revealed)
        st, j = _jreq(f"{base}/agent/orders/{oid}/status", token=tok_other)
        _check("foreign_order_403_status", st == 403 and j.get("code") == "forbidden", str(j))
        st, j = _jreq(f"{base}/agent/orders/{oid}/bundle", token=tok_other)
        _check("foreign_order_403_bundle", st == 403 and j.get("code") == "forbidden", str(j))
        st, j = _jreq(f"{base}/agent/orders/{oid}/run", "POST", {"intake": sample}, token=tok_other)
        _check("foreign_order_403_run", st == 403 and j.get("code") == "forbidden", str(j))

        # unauthenticated -> 401
        st, j = _jreq(f"{base}/agent/orders/{oid}/status")
        _check("unauthenticated_401", st == 401, str(j))

        # non-admin cannot approve even own orders
        st, j = _jreq(f"{base}/intake", "POST", {"order_id": "other_own", "product_id": "client_intake_agent_v1",
                                                 "options": {"business_name": "Other Co"}}, token=tok_other)
        st, j = _jreq(f"{base}/agent/orders/other_own/run", "POST", {"intake": sample}, token=tok_other)
        st, j = _jreq(f"{base}/agent/orders/other_own/approve", "POST", {}, token=tok_other)
        _check("non_admin_approve_403", st == 403, str(j))

        # admin approves owner order (reviewed); delivery still requires payment
        st, j = _reviewed_approve(base, oid, owner="owner_user", token=tok_owner)
        _check("admin_approve_ok", st == 200 and j.get("approved") is True, str(j))

    # ---- no internal exception text in any customer-facing error body ----
    leak_markers = ("Traceback", "  File \"", ".py\"", "Exception:", "Error(")
    leaked = [b for b in _ERROR_BODIES if any(m in b for m in leak_markers)]
    _check("no_internal_exception_text_in_responses", not leaked, (leaked[0][:200] if leaked else ""))

    failed = [c for c in CHECKS if not c[1]]
    print()
    print(f"checks: {len(CHECKS)}  failed: {len(failed)}")
    if failed:
        for name, _, detail in failed:
            print(f"FAILED: {name} {detail}")
        print("STUDIO_AGENT_SERVICE_MVP_HARDENED_FAIL")
        return 1
    print("STUDIO_AGENT_SERVICE_MVP_HARDENED_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
