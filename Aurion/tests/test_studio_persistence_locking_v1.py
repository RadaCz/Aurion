"""A1.2 deterministic persistence closure: shared per-workdir locking for the
Studio agent authority stores — no lost updates, no wall-clock, fail-closed
malformed state."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

import pytest

from studio.agents.client_intake_agent_v1 import compute_run_id, run_client_intake_agent
from studio.agents.order_phases_v1 import (
    get_approval,
    get_phase,
    mark_phase,
    record_human_approval,
    start_revision,
)
from studio.monitoring.agent_run_log_v1 import (
    RUN_STATE_COMMITTED,
    claim_run,
    commit_run_record,
    build_run_record,
    next_run_seq,
    read_run_marker,
    reclaim_run,
    run_log_path,
)
from studio.persistence.locks_v1 import (
    MalformedAuthorityState,
    read_json,
    read_status,
    workdir_key,
    workdir_lock,
    write_atomic_json,
)

pytestmark = [pytest.mark.studio]

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads(
    (REPO_ROOT / "studio" / "templates" / "client_intake_agent_v1" / "sample_input.json")
    .read_text(encoding="utf-8")
)


def _parallel(n: int, fn) -> list:
    results = []
    lock = threading.Lock()
    barrier = threading.Barrier(n)

    def worker(i: int):
        barrier.wait()
        r = fn(i)
        with lock:
            results.append(r)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


# ---------------------------------------------------------------- locks_v1

def test_workdir_key_distinguishes_customers_and_unifies_spellings(tmp_path):
    a = tmp_path / "users" / "a"
    b = tmp_path / "users" / "b"
    a.mkdir(parents=True)
    b.mkdir(parents=True)
    assert workdir_key(str(a)) != workdir_key(str(b))
    # spelling variants of the same directory share one lock object
    variant = str(a / "." / "..") + os.sep + "a"
    assert workdir_key(variant) == workdir_key(str(a))
    assert workdir_lock(variant) is workdir_lock(str(a))


def test_read_json_distinguishes_missing_and_malformed(tmp_path):
    wd = str(tmp_path)
    p = os.path.join(wd, "store.json")
    assert read_json(wd, p)["status"] == read_status.MISSING
    Path(p).write_text("{not json", encoding="utf-8")
    assert read_json(wd, p)["status"] == read_status.MALFORMED
    Path(p).write_text("[1, 2]", encoding="utf-8")  # not an object
    assert read_json(wd, p)["status"] == read_status.MALFORMED
    write_atomic_json(wd, p, {"ok": 1})
    assert read_json(wd, p) == {"status": read_status.OK, "obj": {"ok": 1}}
    assert not os.path.exists(p + ".tmp")  # no tmp debris after success


def test_write_atomic_fails_closed_on_replace_failure(tmp_path, monkeypatch):
    wd = str(tmp_path)
    p = os.path.join(wd, "store.json")
    write_atomic_json(wd, p, {"v": 1})
    before = Path(p).read_bytes()

    def broken_replace(src, dst):
        raise PermissionError("simulated external interference")

    monkeypatch.setattr(os, "replace", broken_replace)
    with pytest.raises(OSError):
        write_atomic_json(wd, p, {"v": 2})
    monkeypatch.undo()
    assert Path(p).read_bytes() == before          # target unchanged
    assert not os.path.exists(p + ".tmp")           # no tmp debris


# ------------------------------------------------------------ phase store

def test_32_parallel_phase_writes_no_lost_update(tmp_path):
    wd = str(tmp_path)
    results = _parallel(32, lambda i: mark_phase(wd, f"order_{i:02d}", "INTAKE_RECEIVED"))
    assert all(r["ok"] for r in results)
    st = json.loads(Path(wd, ".aurion", "status", "agent_orders_status.json").read_text(encoding="utf-8"))
    assert len(st) == 32
    for i in range(32):
        assert st[f"order_{i:02d}"]["phase"] == "INTAKE_RECEIVED"


def test_parallel_approvals_and_revisions_do_not_corrupt_store(tmp_path):
    wd = str(tmp_path)
    oids = [f"ord_{i}" for i in range(8)]
    for oid in oids:
        assert run_client_intake_agent(wd, oid, SAMPLE)["verdict"] == "AGENT_RUN_PASS"

    res = _parallel(
        8, lambda i: record_human_approval(wd, oids[i], approved_by="op", approval_seq=next_run_seq(wd))
    )
    assert all(r["ok"] for r in res)

    # every approval landed, each bound to its own run
    for oid in oids:
        ap = get_approval(wd, oid)
        assert ap["approved"] is True and ap["run_id"]
        assert get_phase(wd, oid) == "APPROVED"

    # now revise half of them in parallel; the rest stay approved
    res = _parallel(4, lambda i: start_revision(wd, oids[i]))
    assert all(r["ok"] and r["revision"] == 1 for r in res)
    for oid in oids[:4]:
        assert get_approval(wd, oid)["approved"] is False
        assert get_phase(wd, oid) == "INTAKE_RECEIVED"
    for oid in oids[4:]:
        assert get_approval(wd, oid)["approved"] is True
        assert get_phase(wd, oid) == "APPROVED"


def test_malformed_status_store_fails_closed(tmp_path):
    wd = str(tmp_path)
    p = Path(wd, ".aurion", "status", "agent_orders_status.json")
    p.parent.mkdir(parents=True)
    p.write_text("{corrupt", encoding="utf-8")
    r = mark_phase(wd, "o1", "INTAKE_RECEIVED")
    assert r["ok"] is False and r["code"] == "authority_store_malformed"
    with pytest.raises(MalformedAuthorityState):
        get_phase(wd, "o1")
    # the corrupt bytes were not overwritten (never treated as fresh store)
    assert p.read_text(encoding="utf-8") == "{corrupt"


# ------------------------------------------------------------- run seq

def test_64_parallel_next_run_seq_unique_monotonic(tmp_path):
    wd = str(tmp_path)
    values = _parallel(64, lambda i: next_run_seq(wd))
    assert sorted(values) == list(range(1, 65))


def test_malformed_seq_store_fails_closed_never_resets(tmp_path):
    wd = str(tmp_path)
    assert next_run_seq(wd) == 1
    p = Path(wd, ".aurion", "status", "agent_run_seq.json")
    p.write_text("garbage", encoding="utf-8")
    with pytest.raises(MalformedAuthorityState):
        next_run_seq(wd)
    p.write_text('{"seq": "high"}', encoding="utf-8")  # wrong type
    with pytest.raises(MalformedAuthorityState):
        next_run_seq(wd)
    assert p.read_text(encoding="utf-8") == '{"seq": "high"}'  # untouched


# ------------------------------------------------------------- run marker

def test_parallel_claim_same_run_id_exactly_one_winner(tmp_path):
    wd = str(tmp_path)
    results = _parallel(16, lambda i: claim_run(wd, "contested"))
    assert results.count(True) == 1 and results.count(False) == 15


def test_same_run_id_in_two_workdirs_both_succeed(tmp_path):
    wd_a = str(tmp_path / "users" / "a")
    wd_b = str(tmp_path / "users" / "b")
    assert claim_run(wd_a, "shared_rid") is True
    assert claim_run(wd_b, "shared_rid") is True


def test_committed_marker_is_never_reclaimed(tmp_path):
    wd = str(tmp_path)
    assert claim_run(wd, "r1")
    rec = build_run_record(
        run_id="r1", order_id="o1", agent_id="a", started_at=1, finished_at=2,
        inputs_present=[], steps_completed=[], outputs_created=[],
        escalations=["human_approval_required"], errors=[],
        approval_state="human_approval_required", verdict="AGENT_RUN_PASS",
    )
    assert commit_run_record(wd, rec, state=RUN_STATE_COMMITTED)["ok"]
    r = reclaim_run(wd, "r1")
    assert r == {"ok": False, "code": "already_committed", "attempt": 1}
    assert read_run_marker(wd, "r1")["state"] == "COMMITTED"


@pytest.mark.parametrize("garbage", ["{broken", '"just a string"', '{"state": "WEIRD"}'])
def test_malformed_marker_fails_closed_no_duplicate_execution(tmp_path, garbage):
    wd = str(tmp_path)
    rid = compute_run_id("oc", SAMPLE)
    mp = Path(wd, ".aurion", "status", "agent_runs", f"{rid}.json")
    mp.parent.mkdir(parents=True)
    mp.write_text(garbage, encoding="utf-8")

    marker = read_run_marker(wd, rid)
    assert marker["state"] == "MALFORMED"
    assert reclaim_run(wd, rid)["code"] == "run_marker_malformed"

    res = run_client_intake_agent(wd, "oc", SAMPLE)
    assert res.get("status") == "rejected"
    assert res["reason_codes"] == ["run_marker_malformed"]
    # fail closed: nothing executed, nothing logged, marker untouched
    assert not os.path.exists(os.path.join(wd, "agent", "oc"))
    assert not os.path.isfile(run_log_path(wd))
    assert mp.read_text(encoding="utf-8") == garbage


# ------------------------------------------- commit authority (A1.2.1)

def _record(rid: str = "r1", verdict: str = "AGENT_RUN_PASS") -> dict:
    return build_run_record(
        run_id=rid, order_id="o1", agent_id="a", started_at=1, finished_at=2,
        inputs_present=[], steps_completed=[], outputs_created=[],
        escalations=["human_approval_required"], errors=[],
        approval_state="human_approval_required", verdict=verdict,
    )


def _authority_bytes(wd: str, rid: str) -> tuple[bytes, bytes]:
    mp = Path(wd, ".aurion", "status", "agent_runs", f"{rid}.json")
    lp = Path(run_log_path(wd))
    return (
        mp.read_bytes() if mp.is_file() else b"",
        lp.read_bytes() if lp.is_file() else b"",
    )


def test_commit_without_claim_is_rejected_and_writes_nothing(tmp_path):
    wd = str(tmp_path)
    res = commit_run_record(wd, _record("orphan"), state=RUN_STATE_COMMITTED)
    assert res["ok"] is False and res["code"] == "not_claimed"
    assert _authority_bytes(wd, "orphan") == (b"", b"")  # no marker, no log


def test_double_commit_produces_exactly_one_log_line(tmp_path):
    wd = str(tmp_path)
    assert claim_run(wd, "r1")
    assert commit_run_record(wd, _record("r1"), state=RUN_STATE_COMMITTED)["ok"] is True
    before = _authority_bytes(wd, "r1")
    res = commit_run_record(wd, _record("r1"), state=RUN_STATE_COMMITTED)
    assert res["ok"] is False and res["code"] == "already_committed"
    assert _authority_bytes(wd, "r1") == before  # byte-stable marker + JSONL
    lines = [ln for ln in Path(run_log_path(wd)).read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 1


def test_commit_over_malformed_marker_rejected_byte_stable(tmp_path):
    wd = str(tmp_path)
    mp = Path(wd, ".aurion", "status", "agent_runs", "r1.json")
    mp.parent.mkdir(parents=True)
    mp.write_text("{broken", encoding="utf-8")
    before = _authority_bytes(wd, "r1")
    res = commit_run_record(wd, _record("r1"), state=RUN_STATE_COMMITTED)
    assert res["ok"] is False and res["code"] == "run_marker_malformed"
    assert _authority_bytes(wd, "r1") == before


def test_commit_over_failed_requires_reclaim_then_succeeds_once(tmp_path):
    wd = str(tmp_path)
    from studio.monitoring.agent_run_log_v1 import RUN_STATE_FAILED

    assert claim_run(wd, "r1")
    assert commit_run_record(wd, _record("r1", "AGENT_RUN_FAILED"), state=RUN_STATE_FAILED)["ok"] is True
    before = _authority_bytes(wd, "r1")

    # direct re-commit over FAILED is rejected (must go through reclaim)
    res = commit_run_record(wd, _record("r1"), state=RUN_STATE_COMMITTED)
    assert res["ok"] is False and res["code"] == "reclaim_required"
    assert _authority_bytes(wd, "r1") == before

    # reclaim -> CLAIMED(attempt 2) -> commit succeeds exactly once
    rc = reclaim_run(wd, "r1")
    assert rc["ok"] is True and rc["attempt"] == 2
    res = commit_run_record(wd, _record("r1"), state=RUN_STATE_COMMITTED)
    assert res["ok"] is True and res["attempt"] == 2
    res = commit_run_record(wd, _record("r1"), state=RUN_STATE_COMMITTED)
    assert res["ok"] is False and res["code"] == "already_committed"
    lines = [ln for ln in Path(run_log_path(wd)).read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 2  # FAILED attempt + COMMITTED attempt, nothing more


# ------------------------------------------- locked reads (A1.2.1)

def test_broken_run_log_line_fails_closed(tmp_path):
    """A corrupt JSONL line must never silently resurrect an older run as
    the latest one — reading fails closed instead."""
    wd = str(tmp_path)
    from studio.monitoring.agent_run_log_v1 import latest_run_record, read_run_records

    assert claim_run(wd, "r1")
    assert commit_run_record(wd, _record("r1"), state=RUN_STATE_COMMITTED)["ok"]
    # corrupt the SECOND (latest) attempt line
    with open(run_log_path(wd), "a", encoding="utf-8", newline="\n") as f:
        f.write('{"schema": "agent_run_log_v1", "order_id": "o1", TRUNCATED\n')
    with pytest.raises(MalformedAuthorityState):
        read_run_records(wd, order_id="o1")
    with pytest.raises(MalformedAuthorityState):
        latest_run_record(wd, "o1")


def test_foreign_schema_lines_are_skipped_not_fatal(tmp_path):
    wd = str(tmp_path)
    from studio.monitoring.agent_run_log_v1 import read_run_records

    assert claim_run(wd, "r1")
    assert commit_run_record(wd, _record("r1"), state=RUN_STATE_COMMITTED)["ok"]
    with open(run_log_path(wd), "a", encoding="utf-8", newline="\n") as f:
        f.write('{"schema": "some_future_schema_v9", "x": 1}\n')
    recs = read_run_records(wd, order_id="o1")
    assert len(recs) == 1 and recs[0]["run_id"] == "r1"


def test_is_run_recorded_uses_locked_marker_projection(tmp_path):
    wd = str(tmp_path)
    from studio.monitoring.agent_run_log_v1 import is_run_recorded

    assert is_run_recorded(wd, "r1") is False
    assert claim_run(wd, "r1")
    assert is_run_recorded(wd, "r1") is True


def test_concurrent_append_and_read_never_torn(tmp_path):
    """Readers under the workdir lock always see whole records."""
    wd = str(tmp_path)
    from studio.monitoring.agent_run_log_v1 import read_run_records

    errors: list = []

    def writer(i: int):
        rid = f"w{i:03d}"
        claim_run(wd, rid)
        commit_run_record(wd, _record(rid), state=RUN_STATE_COMMITTED)
        return True

    def reader(i: int):
        try:
            for rec in read_run_records(wd):
                if rec.get("schema") != "agent_run_log_v1" or not rec.get("run_id"):
                    errors.append(rec)
        except MalformedAuthorityState as e:  # a torn line would surface here
            errors.append(str(e))
        return True

    _parallel(16, lambda i: writer(i) if i % 2 == 0 else reader(i))
    assert errors == []
    assert len(read_run_records(wd)) == 8


# ------------------------------------------------------------- no wall-clock

TRUTH_CRITICAL_STUDIO = (
    "studio/persistence/locks_v1.py",
    "studio/agents/order_phases_v1.py",
    "studio/agents/client_intake_agent_v1.py",
    "studio/agents/artifact_binding_v1.py",
    "studio/monitoring/agent_run_log_v1.py",
    "studio/delivery/agent_delivery_bundle_v1.py",
    "studio/contracts/agent_contract_v1.py",
    "studio/discovery/workflow_discovery_v1.py",
    "studio/discovery/scope_document_v1.py",
    "studio/risk/agent_risk_classifier_v1.py",
)

FORBIDDEN = ("time.sleep", "time.time(", "time.monotonic", "datetime.", "import random", "import uuid")


@pytest.mark.parametrize("rel", TRUTH_CRITICAL_STUDIO)
def test_no_wall_clock_in_truth_critical_studio(rel):
    src = (REPO_ROOT / rel).read_text(encoding="utf-8")
    for pattern in FORBIDDEN:
        assert pattern not in src, f"{pattern} found in {rel}"
