"""Run log (append-only, idempotent, concurrent-safe) + delivery bundle
(deterministic, verifiable, fail-closed) — AGENT_SERVICE_MVP."""

from __future__ import annotations

import json
import threading
import zipfile
from pathlib import Path

import pytest

from studio.agents.client_intake_agent_v1 import run_client_intake_agent
from studio.agents.order_phases_v1 import get_phase, record_human_approval
from studio.delivery.agent_delivery_bundle_v1 import (
    build_agent_delivery_bundle,
    verify_agent_delivery_bundle,
)
from studio.monitoring.agent_run_log_v1 import (
    append_run_record,
    build_run_record,
    customer_projection,
    latest_run_record,
    next_run_seq,
    read_run_records,
    run_log_path,
)

pytestmark = [pytest.mark.studio]

SAMPLE = json.loads(
    (Path(__file__).resolve().parents[1] / "studio" / "templates" / "client_intake_agent_v1" / "sample_input.json")
    .read_text(encoding="utf-8")
)


def _record(run_id: str, order_id: str = "o1", verdict: str = "AGENT_RUN_PASS") -> dict:
    return build_run_record(
        run_id=run_id, order_id=order_id, agent_id="client_intake_agent_v1",
        started_at=1, finished_at=2, inputs_present=["a"], steps_completed=["s"],
        outputs_created=["outputs/scope.md"], escalations=["human_approval_required"],
        errors=[], approval_state="human_approval_required", verdict=verdict,
    )


def _log_lines(wd: str) -> list[str]:
    p = Path(run_log_path(wd))
    return [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()] if p.is_file() else []


def test_append_is_idempotent_by_run_id(tmp_path):
    wd = str(tmp_path)
    assert append_run_record(wd, _record("r1")) == {"ok": True, "duplicate": False}
    assert append_run_record(wd, _record("r1")) == {"ok": True, "duplicate": True}
    assert len(_log_lines(wd)) == 1


def test_concurrent_appends_do_not_duplicate_or_corrupt(tmp_path):
    wd = str(tmp_path)
    results = []
    threads = [
        threading.Thread(target=lambda: results.append(append_run_record(wd, _record("race"))))
        for _ in range(8)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(1 for r in results if not r["duplicate"]) == 1
    lines = _log_lines(wd)
    assert len(lines) == 1
    assert json.loads(lines[0])["run_id"] == "race"  # log line stays parseable


def test_reads_do_not_mutate_state(tmp_path):
    wd = str(tmp_path)
    append_run_record(wd, _record("r1"))
    before = Path(run_log_path(wd)).read_bytes()
    read_run_records(wd)
    latest_run_record(wd, "o1")
    assert Path(run_log_path(wd)).read_bytes() == before


def test_invalid_verdict_rejected():
    with pytest.raises(ValueError):
        _record("rX", verdict="NOT_A_VERDICT")


def test_customer_projection_hides_internal_errors(tmp_path):
    rec = _record("r1")
    rec["errors"] = ["internal_error:RuntimeError"]
    proj = customer_projection(rec)
    assert "errors" not in proj
    assert proj["error_count"] == 1
    assert proj["verdict"] == "AGENT_RUN_PASS"
    # escalation codes are mapped to safe labels
    assert proj["escalations"] == ["Waiting for human approval."]
    assert customer_projection(None) == {"present": False}


def _delivered_order(wd: str, oid: str = "o_deliv") -> str:
    res = run_client_intake_agent(wd, oid, SAMPLE)
    assert res["verdict"] == "AGENT_RUN_PASS"
    ap = record_human_approval(wd, oid, approved_by="op", approval_seq=next_run_seq(wd))
    assert ap["ok"] is True
    return oid


def test_bundle_requires_run_and_approval(tmp_path):
    wd = str(tmp_path)
    assert build_agent_delivery_bundle(wd, "missing")["code"] == "run_required"
    run_client_intake_agent(wd, "o2", SAMPLE)
    assert build_agent_delivery_bundle(wd, "o2")["code"] == "approval_required"


def test_bundle_builds_verifies_and_is_deterministic(tmp_path):
    wd = str(tmp_path)
    oid = _delivered_order(wd)
    b1 = build_agent_delivery_bundle(wd, oid)
    assert b1["ok"] is True
    assert verify_agent_delivery_bundle(b1["zip_path"])["ok"] is True
    data1 = Path(b1["zip_path"]).read_bytes()
    b2 = build_agent_delivery_bundle(wd, oid)
    assert Path(b2["zip_path"]).read_bytes() == data1  # rebuild is byte-identical
    assert get_phase(wd, oid) == "DELIVERY_READY"
    with zipfile.ZipFile(b1["zip_path"]) as z:
        manifest = json.loads(z.read("manifest.json").decode("utf-8"))
        names = set(z.namelist())
        assert {
            "customer_outputs/scope.md",
            "customer_outputs/project_checklist.md",
            "customer_outputs/client_reply_draft.md",
            "customer_outputs/missing_information.json",
            "customer_outputs/escalation_decision.json",
            "customer_outputs/approval_state.json",
        }.issubset(names)
        assert SAMPLE["recurring_task"] in z.read("customer_outputs/scope.md").decode("utf-8")
    assert {i["path"] for i in manifest["files"]} == set(z.namelist()) - {"manifest.json"}


def test_blocked_input_run_is_not_deliverable(tmp_path):
    wd = str(tmp_path)
    bad = dict(SAMPLE)
    bad["desired_output"] = ""
    res = run_client_intake_agent(wd, "o3", bad)
    assert res["verdict"] == "AGENT_RUN_BLOCKED_INPUT"
    # approval impossible (phase never reached AWAITING_HUMAN_APPROVAL)
    ap = record_human_approval(wd, "o3", approved_by="op", approval_seq=1)
    assert ap["ok"] is False
    assert build_agent_delivery_bundle(wd, "o3")["code"] == "approval_required"


@pytest.mark.parametrize(
    "evil_name",
    ["../escape.txt", "..\\escape.txt", "/abs.txt", "C:/x.txt", "a/../b.txt"],
)
def test_verify_rejects_unsafe_archive_names(tmp_path, evil_name):
    zp = tmp_path / "evil.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr(evil_name, b"x")
        z.writestr("manifest.json", b"{}")
    assert verify_agent_delivery_bundle(str(zp))["code"] == "unsafe_archive_path"


def test_verify_fails_closed_on_corruption(tmp_path):
    wd = str(tmp_path)
    oid = _delivered_order(wd)
    src = build_agent_delivery_bundle(wd, oid)["zip_path"]

    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(src) as s, zipfile.ZipFile(tampered, "w") as d:
        for n in s.namelist():
            d.writestr(n, s.read(n) + (b"x" if n == "scope.md" else b""))
    assert verify_agent_delivery_bundle(str(tampered))["code"] == "hash_mismatch"

    missing = tmp_path / "missing.zip"
    with zipfile.ZipFile(src) as s, zipfile.ZipFile(missing, "w") as d:
        for n in s.namelist():
            if n != "runbook.md":
                d.writestr(n, s.read(n))
    assert verify_agent_delivery_bundle(str(missing))["code"] == "file_set_mismatch"

    not_zip = tmp_path / "not.zip"
    not_zip.write_bytes(b"garbage")
    assert verify_agent_delivery_bundle(str(not_zip))["code"] == "zip_invalid"
