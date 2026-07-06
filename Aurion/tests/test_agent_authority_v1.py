"""A1.1 authority invariants: approval↔artifact binding, revisions, versioned
run identity, authoritative phases, finalize/GET split (parametrized)."""

from __future__ import annotations

import hashlib
import json
import os
import zipfile
from pathlib import Path

import pytest

from studio.agents.client_intake_agent_v1 import compute_run_id, run_client_intake_agent
from studio.agents.order_phases_v1 import (
    get_approval,
    get_phase,
    get_revision,
    mark_phase,
    record_human_approval,
    start_revision,
)
from studio.delivery.agent_delivery_bundle_v1 import (
    build_agent_delivery_bundle,
    check_delivery_allowed,
)
from studio.monitoring.agent_run_log_v1 import next_run_seq, read_run_records

pytestmark = [pytest.mark.studio]

SAMPLE = json.loads(
    (Path(__file__).resolve().parents[1] / "studio" / "templates" / "client_intake_agent_v1" / "sample_input.json")
    .read_text(encoding="utf-8")
)


def _approved_order(wd: str, oid: str = "o1", intake: dict | None = None) -> dict:
    res = run_client_intake_agent(wd, oid, intake or SAMPLE)
    assert res["verdict"] == "AGENT_RUN_PASS", res
    ap = record_human_approval(wd, oid, approved_by="op", approval_seq=next_run_seq(wd))
    assert ap["ok"] is True
    return res


def test_approval_record_is_bound_to_artifacts(tmp_path):
    wd = str(tmp_path)
    res = _approved_order(wd)
    ap = get_approval(wd, "o1")
    assert ap["approved"] is True
    assert ap["run_id"] == res["run_id"]
    assert len(ap["contract_sha256"]) == 64
    assert len(ap["outputs_manifest_sha256"]) == 64
    assert check_delivery_allowed(wd, "o1") == {"ok": True, "code": ""}


@pytest.mark.parametrize(
    "tamper",
    [
        ("outputs/scope.md", "appended\n"),                # output change
        ("agent_contract.json", " "),                      # contract change
    ],
    ids=["output_tampered", "contract_tampered"],
)
def test_artifact_change_invalidates_approval(tmp_path, tamper):
    wd = str(tmp_path)
    _approved_order(wd)
    rel, suffix = tamper
    p = Path(wd) / "agent" / "o1" / rel
    p.write_text(p.read_text(encoding="utf-8") + suffix, encoding="utf-8")
    gate = check_delivery_allowed(wd, "o1")
    assert gate == {"ok": False, "code": "approval_required"}
    assert build_agent_delivery_bundle(wd, "o1")["code"] == "approval_required"


def test_revision_flow_run_b_needs_its_own_approval(tmp_path):
    """P0.1 failing-first scenario (fixed): approval of run A can never
    deliver run B; revision + new approval is the only path."""
    wd = str(tmp_path)
    res_a = _approved_order(wd)

    # A new run post-approval is rejected outright (P0.3).
    intake_b = dict(SAMPLE)
    intake_b["recurring_task"] = "Different task B entirely: sort supplier invoices weekly"
    rejected = run_client_intake_agent(wd, "o1", intake_b)
    assert rejected.get("status") == "rejected"
    assert rejected["reason_codes"] == ["revision_required"]
    assert get_phase(wd, "o1") == "APPROVED"

    # Explicit revision voids the approval and reopens the workflow.
    rev = start_revision(wd, "o1")
    assert rev == {"ok": True, "code": "", "revision": 1}
    assert get_approval(wd, "o1")["approved"] is False
    assert get_phase(wd, "o1") == "INTAKE_RECEIVED"

    res_b = run_client_intake_agent(wd, "o1", intake_b)
    assert res_b["verdict"] == "AGENT_RUN_PASS"
    assert res_b["run_id"] != res_a["run_id"]

    # Bundle B must be rejected until run B has its OWN approval.
    assert build_agent_delivery_bundle(wd, "o1")["code"] == "approval_required"

    ap = record_human_approval(wd, "o1", approved_by="op", approval_seq=next_run_seq(wd))
    assert ap["ok"] is True and ap["approval"]["run_id"] == res_b["run_id"]
    built = build_agent_delivery_bundle(wd, "o1")
    assert built["ok"] is True

    # The delivered evidence is bound to run B, never run A.
    with zipfile.ZipFile(built["zip_path"]) as z:
        evidence = json.loads(z.read("run_evidence.json").decode("utf-8"))
    assert evidence["run"]["run_id"] == res_b["run_id"]
    assert evidence["approval"]["run_id"] == res_b["run_id"]
    assert res_a["run_id"] not in json.dumps(evidence)

    # Approval history preserved for audit.
    raw = json.loads((Path(wd) / ".aurion" / "status" / "agent_approvals.json").read_text(encoding="utf-8"))
    history = raw["o1"]["history"]
    assert len(history) == 1 and history[0]["run_id"] == res_a["run_id"]
    assert history[0]["voided_by_revision"] == 1


def test_revision_number_is_part_of_run_identity(tmp_path):
    wd = str(tmp_path)
    _approved_order(wd)
    start_revision(wd, "o1")
    assert get_revision(wd, "o1") == 1
    # Same payload, new revision => new run id; the old committed result is
    # NOT replayed.
    res = run_client_intake_agent(wd, "o1", SAMPLE)
    assert res["duplicate"] is False
    assert res["run_id"] == compute_run_id("o1", SAMPLE, revision=1)
    assert res["run_id"] != compute_run_id("o1", SAMPLE, revision=0)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"revision": 1},
        {"impl_version": 99},
        {"contract_version": 99},
        {"requested_mode": "human_in_the_loop"},
    ],
    ids=["revision", "impl_version", "contract_version", "mode"],
)
def test_versioned_run_identity(kwargs):
    base = compute_run_id("ox", SAMPLE)
    assert compute_run_id("ox", SAMPLE, **kwargs) != base


def test_run_identity_is_order_scoped():
    # Same intake on two different orders must never share a run identity
    # (a cross-order cache hit would leak one customer's stored result into
    # another customer's order).
    assert compute_run_id("ox", SAMPLE) != compute_run_id("oy", SAMPLE)


def test_mark_phase_rejections_are_authoritative(tmp_path):
    wd = str(tmp_path)
    run_client_intake_agent(wd, "o1", SAMPLE)
    assert get_phase(wd, "o1") == "AWAITING_HUMAN_APPROVAL"
    # Skipping steps or moving backwards is rejected...
    assert mark_phase(wd, "o1", "DELIVERY_READY")["code"] == "invalid_transition"
    assert mark_phase(wd, "o1", "DISCOVERY_COMPLETE")["code"] == "invalid_transition"
    # ...and APPROVED is unreachable except through the approval API.
    assert mark_phase(wd, "o1", "APPROVED")["code"] == "approval_only_via_approval_api"
    assert get_phase(wd, "o1") == "AWAITING_HUMAN_APPROVAL"


def test_phase_authority_failure_fails_closed_without_pass_log(tmp_path, monkeypatch):
    """A rejected transition mid-run must produce FAILED (customer-safe code),
    never a PASS record."""
    import studio.agents.client_intake_agent_v1 as agent_mod

    wd = str(tmp_path)
    real = agent_mod.mark_phase

    def sabotage(workdir, oid, phase):
        if phase == "VALIDATION_COMPLETE":
            return {"ok": False, "phase": "", "code": "invalid_transition"}
        return real(workdir, oid, phase)

    monkeypatch.setattr(agent_mod, "mark_phase", sabotage)
    res = run_client_intake_agent(wd, "o1", SAMPLE)
    assert res["verdict"] == "AGENT_RUN_FAILED"
    assert res["reason_codes"] == ["invalid_transition"]
    recs = read_run_records(wd, order_id="o1")
    assert len(recs) == 1 and recs[0]["verdict"] == "AGENT_RUN_FAILED"
    # scope.md was never drafted after the failed transition
    assert not (Path(wd) / "agent" / "o1" / "outputs" / "scope.md").exists()


def test_start_revision_requires_existing_workflow(tmp_path):
    assert start_revision(str(tmp_path), "ghost")["ok"] is False
