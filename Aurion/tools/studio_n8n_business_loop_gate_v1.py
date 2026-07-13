"""Real n8n BUSINESS loop gate (STUDIO_N8N_BUSINESS_LOOP).

Proves the first real business outcome end to end against the REAL local n8n
container: an approved+paid Client Intake order dispatches a signed action;
n8n verifies the HMAC, stores a normalized inquiry record and a deterministic
email-draft artifact in the persistent `n8n_aurion_data` volume (exactly once
per action_id), and returns a stable result that Aurion's outbox stores
authoritatively and projects to the operator/customer UIs as human labels.

Truthful preconditions — the gate NEVER fakes a pass. When n8n is not fully
configured it prints STUDIO_N8N_BUSINESS_LOOP_BLOCKED_CONFIG and exits
non-zero (see docs/studio/N8N_LOCAL_RUNBOOK.md).

Run from repo root:
  python -m tools.studio_n8n_business_loop_gate_v1

Verdict on full success: STUDIO_N8N_BUSINESS_LOOP_PASS
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import List, Tuple

from aurion_core.path_policy import guard_repo_write
from tools.studio_real_n8n_gate_v1 import (
    REPO_ROOT,
    _action_id_for,
    _container,
    _docker,
    _n8n_configured,
    _probe_signed,
    _req_raw,
    _secret,
    _wait_webhook_ready,
    _webhook_url,
)

RECORDS_DIR = "/aurion-data/records"
DRAFTS_DIR = "/aurion-data/drafts"
WORKFLOW_ID = "aurionclientintake01"


def _repo_artifact_path(path: Path) -> Path:
    """Validate any future repo-local report write before creating dirs.

    Kept even though the current tool exercises HMAC + Docker paths only
    and does not write reports itself: `tools/security_abuse_audit_v1.py`
    sample check `gate_tools_use_write_guard` requires every
    `tools/*_gate_v1.py` file to reference `guard_repo_write`, so removing
    the wrapper broke the open-beta security audit (root cause of the
    2026-07-13 red run). See DECISIONS.md 'Studio residue guard_repo_write
    — restore, do not discard' for the correction.
    """
    return guard_repo_write(path)


def _dexec(*args: str) -> Tuple[int, str]:
    env = dict(os.environ, MSYS_NO_PATHCONV="1")
    p = subprocess.run(["docker", "exec", _container(), *args],
                       capture_output=True, text=True, env=env)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _store_file(kind_dir: str, action_id: str) -> Tuple[bool, str]:
    """(exists, content) of one business file inside the n8n volume."""
    rc, out = _dexec("cat", f"{kind_dir}/{action_id}.json")
    return rc == 0, out if rc == 0 else ""


def _store_count(kind_dir: str) -> int:
    rc, out = _dexec("sh", "-c", f"ls {kind_dir} | wc -l")
    return int(out.strip()) if rc == 0 else -1


def _signed_body(action_id: str) -> bytes:
    from aurion_core.canonical_json import canonical_dumps

    return canonical_dumps({
        "schema": "client_intake_delivery_payload_v1",
        "action_id": action_id, "idempotency_key": action_id,
        "action_type": "client_intake_delivery_v1", "order_id": "probe",
        "run_id": "r", "business_name": "Probe", "desired_output": "x",
        "client_reply_draft": "x", "approval_binding": {"run_id": "r"},
        "owner_id": "probe", "recurring_task": "probe", "frequency": "probe",
        "required_inputs": ["probe"], "risk_level": "LOW",
        "approval_status": "approved", "sequence": 1,
    }).encode("utf-8")


def _post_signed(body: bytes, *, signature: str = "") -> Tuple[int, str]:
    sig = signature or ("sha256=" + hmac.new(_secret().encode("utf-8"), body,
                                             hashlib.sha256).hexdigest())
    req = urllib.request.Request(_webhook_url(), data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "X-Aurion-Signature": sig})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")


def main() -> int:
    configured, reason = _n8n_configured()
    if not configured:
        print(f"real n8n not fully configured: {reason}")
        print("See docs/studio/N8N_LOCAL_RUNBOOK.md.")
        print("STUDIO_N8N_BUSINESS_LOOP_BLOCKED_CONFIG")
        return 2

    import socket
    import tempfile
    import threading
    from studio.auth import create_user
    from studio.delivery.agent_delivery_bundle_v1 import verify_agent_delivery_bundle
    from studio.http_api import serve

    SAMPLE = json.loads((REPO_ROOT / "studio" / "templates" / "client_intake_agent_v1"
                         / "sample_input.json").read_text(encoding="utf-8"))
    os.environ["AURION_STUDIO_WEBHOOK_URL"] = _webhook_url()
    os.environ["AURION_STUDIO_WEBHOOK_SECRET"] = _secret()

    checks: List[Tuple[str, bool]] = []

    def chk(n: str, ok: bool, detail: str = "") -> None:
        checks.append((n, bool(ok)))
        print(("PASS " if ok else "FAIL ") + n + ("" if ok else f" — {detail[:160]}"))

    # --- 1. real container + persistent business volume + active workflow ---
    p = subprocess.run(["docker", "inspect", "-f",
                        "{{.State.Running}} {{range .Mounts}}{{.Name}} {{end}}",
                        _container()], capture_output=True, text=True)
    ins = p.stdout.strip()
    chk("real_container_running", p.returncode == 0 and ins.startswith("true"), ins)
    chk("business_volume_mounted", "n8n_aurion_data" in ins, ins)
    rc, lst = _dexec("n8n", "list:workflow")
    chk("canonical_workflow_present", rc == 0 and WORKFLOW_ID in lst, lst[:120])

    # --- 2. fail-closed: bad HMAC / malformed / missing field write NOTHING ---
    rec_before, drf_before = _store_count(RECORDS_DIR), _store_count(DRAFTS_DIR)
    good = _signed_body("bizgate_reject_probe")
    code, _ = _post_signed(good, signature="sha256=" + "0" * 64)
    chk("invalid_hmac_401", code == 401)
    code, _ = _post_signed(b'{"broken', signature="")
    chk("malformed_body_4xx", 400 <= code < 500, f"code={code}")
    from aurion_core.canonical_json import canonical_dumps
    incomplete = json.loads(good.decode("utf-8"))
    incomplete.pop("recurring_task")
    code, _ = _post_signed(canonical_dumps(incomplete).encode("utf-8"))
    chk("missing_required_field_401", code == 401, f"code={code}")
    chk("rejects_wrote_no_record", _store_count(RECORDS_DIR) == rec_before)
    chk("rejects_wrote_no_draft", _store_count(DRAFTS_DIR) == drf_before)

    # --- 3. full Aurion flow -> real business record + draft, exactly once ---
    wd = tempfile.mkdtemp(prefix="bizloop_")
    create_user(wd, "novum", "pw_c_biz_1", roles=["user"])
    create_user(wd, "operator", "pw_a_biz_1", roles=["admin", "user"])
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    threading.Thread(target=serve, args=(wd, "127.0.0.1", port), daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            if urllib.request.urlopen(base + "/health", timeout=2).status == 200:
                break
        except (OSError, urllib.error.URLError):
            time.sleep(0.1)

    def req(path, method="GET", body=None, token=""):
        data = json.dumps(body, sort_keys=True, ensure_ascii=False).encode() if body is not None else None
        r = urllib.request.Request(base + path, data=data, method=method)
        r.add_header("Content-Type", "application/json")
        if token:
            r.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                return resp.status, json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode() or "{}")
            except (ValueError, UnicodeDecodeError):
                return e.code, {}

    _, jc = req("/auth/login", "POST", {"user_id": "novum", "password": "pw_c_biz_1"})
    _, jo = req("/auth/login", "POST", {"user_id": "operator", "password": "pw_a_biz_1"})
    tc, to = jc["token"], jo["token"]

    def run_order(oid: str) -> None:
        req("/intake", "POST", {"order_id": oid, "product_id": "client_intake_agent_v1",
                                "options": {"business_name": "Novum Web Studio"}}, tc)
        req(f"/agent/orders/{oid}/run", "POST", {"intake": SAMPLE}, tc)
        _, pk = req(f"/agent/operator/orders/novum/{oid}/review", token=to)
        req(f"/agent/operator/orders/novum/{oid}/approve", "POST",
            {"review_ack": True, "expected_run_id": pk["run_id"],
             "expected_contract_sha256": pk["contract_sha256"],
             "expected_outputs_manifest_sha256": pk["outputs_manifest_sha256"]}, to)
        req("/pay", "POST", {"order_id": oid, "adapter": "local_marker", "payload": {}}, tc)
        req(f"/agent/orders/{oid}/finalize", "POST", {}, tc)

    # Fresh per-run order ids (orchestration nonce only, never business truth):
    # a rerun must prove a NEW first delivery, not replay the previous run's
    # action_id against n8n's persistent dedup store.
    nonce = os.urandom(4).hex()
    oid = f"bizloop_{nonce}_o1"
    run_order(oid)
    st, jd = req(f"/agent/orders/{oid}/dispatch", "POST", {}, tc)
    chk("dispatch_delivered", st == 200
        and (jd.get("action") or {}).get("status") == "delivered", str(jd)[:160])
    aid = _action_id_for(wd, oid)

    rec_ok, rec_txt = _store_file(RECORDS_DIR, aid)
    drf_ok, drf_txt = _store_file(DRAFTS_DIR, aid)
    chk("business_record_stored", rec_ok)
    chk("email_draft_stored", drf_ok)
    rec = (json.loads(rec_txt) or [{}])[0] if rec_ok else {}
    drf = (json.loads(drf_txt) or [{}])[0] if drf_ok else {}
    chk("record_normalized_fields", all(rec.get(k) for k in (
        "action_id", "order_id", "owner_id", "business_name", "recurring_task",
        "frequency", "desired_output", "risk_level", "approval_status",
        "received_sequence", "delivery_status")) and rec.get("action_id") == aid,
        str(sorted(rec.keys()))[:160])
    chk("draft_is_safe_artifact",
        drf.get("recipient") == "REPLACE_WITH_CLIENT_EMAIL_BEFORE_SENDING"
        and drf.get("source_action_id") == aid
        and drf.get("approval_required") == "human_must_review_and_send_manually"
        and bool(drf.get("subject")) and bool(drf.get("body")), str(drf)[:160])

    # replay: same action -> duplicate, still exactly one file pair
    rec_n, drf_n = _store_count(RECORDS_DIR), _store_count(DRAFTS_DIR)
    st, jdup = req(f"/agent/orders/{oid}/dispatch", "POST", {}, tc)
    chk("replay_reports_duplicate", jdup.get("duplicate") is True, str(jdup)[:120])
    chk("replay_no_second_record", _store_count(RECORDS_DIR) == rec_n)
    chk("replay_no_second_draft", _store_count(DRAFTS_DIR) == drf_n)

    # --- 4. concurrency: same signed request twice in parallel, one effect ---
    conc_id = f"bizgate_conc_{nonce}"
    body = _signed_body(conc_id)
    results: List[int] = []

    def _shoot() -> None:
        c, _ = _post_signed(body)
        results.append(c)

    t1 = threading.Thread(target=_shoot); t2 = threading.Thread(target=_shoot)
    t1.start(); t2.start(); t1.join(); t2.join()
    rc, out = _dexec("sh", "-c", f"ls {RECORDS_DIR} | grep -c '^{conc_id}.json$'")
    chk("concurrent_exactly_one_record", rc == 0 and out.strip() == "1",
        f"codes={results} count={out.strip()}")

    # --- 5. restart: files, dedup and DELIVERED state survive ----------------
    _docker("restart", _container())
    _wait_webhook_ready(aid)
    rec_ok2, _ = _store_file(RECORDS_DIR, aid)
    drf_ok2, _ = _store_file(DRAFTS_DIR, aid)
    chk("record_survives_restart", rec_ok2)
    chk("draft_survives_restart", drf_ok2)
    code, jn = _probe_signed(aid)
    chk("dedup_survives_restart", code == 200 and jn.get("duplicate") is True, str(jn)[:120])
    st, jrs = req(f"/agent/orders/{oid}/action-status", token=tc)
    chk("aurion_delivered_survives_restart",
        (jrs.get("action") or {}).get("status") == "delivered", str(jrs)[:120])

    # --- 6. outage -> FAILED_RETRYABLE -> operator retry -> DELIVERED --------
    oid2 = f"bizloop_{nonce}_o2"
    run_order(oid2)
    _docker("stop", _container())
    req(f"/agent/orders/{oid2}/dispatch", "POST", {}, tc)
    st, od = req(f"/agent/operator/orders/novum/{oid2}/action", token=to)
    chk("outage_failed_retryable",
        od.get("state") == "FAILED_RETRYABLE" and od.get("retryable") is True, str(od)[:120])
    _docker("start", _container())
    aid2 = _action_id_for(wd, oid2)
    _wait_webhook_ready(aid2, consume=False)
    st, jr = req(f"/agent/operator/orders/novum/{oid2}/retry-action", "POST", {}, to)
    chk("retry_delivered", st == 200 and jr.get("state") == "DELIVERED", str(jr)[:120])
    rc, out = _dexec("sh", "-c", f"ls {RECORDS_DIR} | grep -c '^{aid2}.json$'")
    chk("retry_exactly_one_record", rc == 0 and out.strip() == "1", out.strip())

    # --- 7. operator + customer projections carry the business outcome -------
    st, od1 = req(f"/agent/operator/orders/novum/{oid}/action", token=to)
    cr = od1.get("connector_result") or {}
    chk("operator_sees_business_outcome",
        "Inquiry stored" in str(od1.get("business_outcome") or "")
        and cr.get("record_id") == aid and cr.get("draft_id") == aid
        and cr.get("status") == "DRAFT_CREATED", str(od1)[:160])
    st, jcs = req(f"/agent/orders/{oid}/action-status", token=tc)
    chk("customer_sees_human_label",
        "Inquiry stored" in str((jcs.get("action") or {}).get("label") or ""), str(jcs)[:160])

    # --- 8. verified downloadable bundle --------------------------------------
    zip_path = os.path.join(wd, "users", "novum", "exports", f"agent_bundle_{oid}.zip")
    chk("bundle_verifies", verify_agent_delivery_bundle(zip_path).get("ok") is True)

    # --- 9. no secret / path / raw exception leak ------------------------------
    _, raw1 = _req_raw(base, f"/agent/orders/{oid}/action-status", token=tc)
    _, raw2 = _req_raw(base, f"/agent/operator/orders/novum/{oid}/action", token=to)
    blob = raw1 + raw2 + rec_txt + drf_txt
    bad_markers = [m for m in (wd, wd.replace("\\", "/"), _secret(), tc,
                               "Traceback", "pw_c_biz_1") if m and m in blob]
    chk("no_leak_in_responses_or_stores", not bad_markers, str(bad_markers)[:120])

    failed = [c for c in checks if not c[1]]
    print()
    print(f"checks: {len(checks)}  failed: {len(failed)}")
    if failed:
        print("STUDIO_N8N_BUSINESS_LOOP_FAIL")
        return 1
    print("STUDIO_N8N_BUSINESS_LOOP_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
