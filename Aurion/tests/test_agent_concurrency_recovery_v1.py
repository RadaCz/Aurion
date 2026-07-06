"""A1.1 concurrency + crash-recovery: claim-before-side-effects, exactly-once
execution, deterministic recovery after injected failures."""

from __future__ import annotations

import json
import os
import threading
import zipfile
from pathlib import Path

import pytest

import studio.agents.client_intake_agent_v1 as agent_mod
import studio.agents.order_phases_v1 as phases_mod
from studio.agents.client_intake_agent_v1 import compute_run_id, run_client_intake_agent
from studio.agents.order_phases_v1 import get_phase, record_human_approval
from studio.delivery.agent_delivery_bundle_v1 import (
    build_agent_delivery_bundle,
    verify_agent_delivery_bundle,
)
from studio.monitoring.agent_run_log_v1 import (
    claim_run,
    next_run_seq,
    read_run_marker,
    run_log_path,
)

pytestmark = [pytest.mark.studio]

SAMPLE = json.loads(
    (Path(__file__).resolve().parents[1] / "studio" / "templates" / "client_intake_agent_v1" / "sample_input.json")
    .read_text(encoding="utf-8")
)


def _log_lines(wd: str) -> list[str]:
    p = Path(run_log_path(wd))
    return [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()] if p.is_file() else []


class _Crash(BaseException):
    """Simulated process death — deliberately NOT an Exception subclass so the
    runner's fail-closed handler cannot catch it."""


def test_eight_concurrent_runs_execute_exactly_once(tmp_path):
    wd = str(tmp_path)
    results = []
    lock = threading.Lock()

    def worker():
        r = run_client_intake_agent(wd, "oc", SAMPLE)
        with lock:
            results.append(r)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    committed = [r for r in results if r.get("duplicate") is False]
    others = [r for r in results if r.get("duplicate") is not False]
    assert len(committed) == 1, [r.get("reason_codes") for r in results]
    assert committed[0]["verdict"] == "AGENT_RUN_PASS"
    # losers are duplicate / in-progress and never produced a second log line
    assert len(others) == 7
    assert len(_log_lines(wd)) == 1
    # one output set only
    outputs = sorted(os.listdir(os.path.join(wd, "agent", "oc", "outputs")))
    assert outputs == [
        "approval_state.json", "client_reply_draft.md", "escalation_decision.json",
        "missing_information.json", "project_checklist.md", "scope.md",
    ]
    # everyone that got a full result agrees on the run
    run_id = committed[0]["run_id"]
    for r in results:
        assert r["run_id"] == run_id


def test_same_run_identity_is_isolated_by_customer_workdir(tmp_path, monkeypatch):
    """Two customers may use the same order id and intake concurrently.

    The in-process active registry must not treat matching run ids in distinct
    per-user workdirs as the same execution.
    """
    wd_a = str(tmp_path / "users" / "a")
    wd_b = str(tmp_path / "users" / "b")
    entered = threading.Event()
    release = threading.Event()
    real_execute = agent_mod._execute

    def paused_execute(workdir, *args, **kwargs):
        if os.path.normcase(os.path.realpath(workdir)) == os.path.normcase(os.path.realpath(wd_a)):
            entered.set()
            assert release.wait(timeout=10)
        return real_execute(workdir, *args, **kwargs)

    monkeypatch.setattr(agent_mod, "_execute", paused_execute)
    result_a = []
    thread = threading.Thread(
        target=lambda: result_a.append(run_client_intake_agent(wd_a, "same_order", SAMPLE))
    )
    thread.start()
    assert entered.wait(timeout=10)

    result_b = run_client_intake_agent(wd_b, "same_order", SAMPLE)
    release.set()
    thread.join(timeout=10)

    assert not thread.is_alive()
    assert result_b["verdict"] == "AGENT_RUN_PASS"
    assert result_a[0]["verdict"] == "AGENT_RUN_PASS"
    assert result_a[0]["run_id"] == result_b["run_id"]
    assert len(_log_lines(wd_a)) == len(_log_lines(wd_b)) == 1


def test_claim_happens_before_any_side_effect(tmp_path, monkeypatch):
    """Crash injected BEFORE the first workflow write: the claim marker must
    already exist, and nothing else may have been touched."""
    wd = str(tmp_path)

    def die(workdir, oid):
        raise _Crash()

    monkeypatch.setattr(agent_mod, "begin_run", die)
    with pytest.raises(_Crash):
        run_client_intake_agent(wd, "oc", SAMPLE)

    rid = compute_run_id("oc", SAMPLE)
    marker = read_run_marker(wd, rid)
    assert marker is not None and marker["state"] == "CLAIMED"
    assert not os.path.exists(os.path.join(wd, "agent", "oc"))  # no intake/outputs
    assert _log_lines(wd) == []                                  # no log
    assert get_phase(wd, "oc") == ""                             # no phase write


@pytest.mark.parametrize(
    "crash_point",
    ["during_output_write", "after_outputs_before_log"],
)
def test_crash_recovery_is_exactly_once_and_idempotent(tmp_path, monkeypatch, crash_point):
    wd = str(tmp_path)
    rid = compute_run_id("oc", SAMPLE)

    if crash_point == "during_output_write":
        real = agent_mod._write_text

        def flaky(path, content):
            if path.endswith("scope.md"):
                raise _Crash()
            return real(path, content)

        monkeypatch.setattr(agent_mod, "_write_text", flaky)
    else:
        def boom(workdir, record, *, state):
            raise _Crash()

        monkeypatch.setattr(agent_mod, "commit_run_record", boom)

    with pytest.raises(_Crash):
        run_client_intake_agent(wd, "oc", SAMPLE)

    # After the "crash": claim debris, no false PASS anywhere.
    marker = read_run_marker(wd, rid)
    assert marker is not None and marker["state"] == "CLAIMED"
    assert _log_lines(wd) == []

    # Restart (patches undone) -> deterministic reclaim executes exactly once.
    monkeypatch.undo()
    res = run_client_intake_agent(wd, "oc", SAMPLE)
    assert res["verdict"] == "AGENT_RUN_PASS" and res["duplicate"] is False
    marker = read_run_marker(wd, rid)
    assert marker["state"] == "COMMITTED" and marker["attempt"] == 2
    assert len(_log_lines(wd)) == 1

    # Recovery is idempotent: repeated recovery attempts change nothing.
    res2 = run_client_intake_agent(wd, "oc", SAMPLE)
    assert res2["duplicate"] is True and res2["verdict"] == "AGENT_RUN_PASS"
    assert len(_log_lines(wd)) == 1


def test_stale_claim_marker_does_not_block_order_forever(tmp_path):
    """A marker without a result (e.g. power loss) must be recoverable."""
    wd = str(tmp_path)
    rid = compute_run_id("oc", SAMPLE)
    assert claim_run(wd, rid) is True  # simulate foreign dead claimant

    res = run_client_intake_agent(wd, "oc", SAMPLE)
    assert res["verdict"] == "AGENT_RUN_PASS" and res["duplicate"] is False
    assert read_run_marker(wd, rid)["state"] == "COMMITTED"
    assert len(_log_lines(wd)) == 1


def test_failed_attempt_is_audited_and_retryable(tmp_path, monkeypatch):
    """An OSError during the run fails closed (FAILED, no PASS log) and a
    later retry recovers; both attempts stay in the append-only log."""
    wd = str(tmp_path)
    real = agent_mod._write_text

    def flaky(path, content):
        if path.endswith("scope.md"):
            raise OSError("disk full")
        return real(path, content)

    monkeypatch.setattr(agent_mod, "_write_text", flaky)
    res = run_client_intake_agent(wd, "oc", SAMPLE)
    assert res["verdict"] == "AGENT_RUN_FAILED"
    assert res["reason_codes"] == ["internal_error"]
    lines = _log_lines(wd)
    assert len(lines) == 1 and json.loads(lines[0])["verdict"] == "AGENT_RUN_FAILED"

    monkeypatch.undo()
    res2 = run_client_intake_agent(wd, "oc", SAMPLE)
    assert res2["verdict"] == "AGENT_RUN_PASS" and res2["duplicate"] is False
    lines = _log_lines(wd)
    assert len(lines) == 2  # append-only audit of both attempts
    assert json.loads(lines[-1])["verdict"] == "AGENT_RUN_PASS"


def test_crash_after_approval_before_phase_write_heals(tmp_path, monkeypatch):
    wd = str(tmp_path)
    res = run_client_intake_agent(wd, "oc", SAMPLE)
    assert res["verdict"] == "AGENT_RUN_PASS"

    real = phases_mod._write_order_record

    def die_on_approval(workdir, oid, **kwargs):
        if kwargs.get("kind") == "approval":
            raise _Crash()
        return real(workdir, oid, **kwargs)

    monkeypatch.setattr(phases_mod, "_write_order_record", die_on_approval)
    with pytest.raises(_Crash):
        record_human_approval(wd, "oc", approved_by="op", approval_seq=next_run_seq(wd))

    # Approval stored, phase stuck in AWAITING — the idempotent re-approve heals it.
    monkeypatch.undo()
    assert get_phase(wd, "oc") == "AWAITING_HUMAN_APPROVAL"
    healed = record_human_approval(wd, "oc", approved_by="op", approval_seq=next_run_seq(wd))
    assert healed["ok"] is True and healed["duplicate"] is True
    assert get_phase(wd, "oc") == "APPROVED"
    # Approval still bound to the run it approved.
    assert healed["approval"]["run_id"] == res["run_id"]


def test_crash_during_bundle_tmp_write_leaves_no_valid_partial_zip(tmp_path, monkeypatch):
    wd = str(tmp_path)
    run_client_intake_agent(wd, "oc", SAMPLE)
    record_human_approval(wd, "oc", approved_by="op", approval_seq=next_run_seq(wd))

    import studio.delivery.agent_delivery_bundle_v1 as delivery_mod

    real_zipfile = delivery_mod.zipfile.ZipFile

    def broken_zip(*args, **kwargs):
        raise OSError("simulated crash during tmp write")

    monkeypatch.setattr(delivery_mod.zipfile, "ZipFile", broken_zip)
    built = build_agent_delivery_bundle(wd, "oc")
    assert built["ok"] is False and built["code"] == "write_failed"

    zip_path = Path(wd) / "exports" / "agent_bundle_oc.zip"
    assert not zip_path.exists()  # no final artifact from a failed build
    assert get_phase(wd, "oc") == "APPROVED"  # never reached DELIVERY_READY

    # A hand-planted partial/corrupt ZIP is never considered valid.
    monkeypatch.setattr(delivery_mod.zipfile, "ZipFile", real_zipfile)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    zip_path.write_bytes(b"PK\x03\x04 partial garbage")
    assert verify_agent_delivery_bundle(str(zip_path))["code"] == "zip_invalid"

    # Retry after "restart" succeeds and verifies.
    zip_path.unlink()
    built = build_agent_delivery_bundle(wd, "oc")
    assert built["ok"] is True
    assert verify_agent_delivery_bundle(built["zip_path"])["ok"] is True
    with zipfile.ZipFile(built["zip_path"]) as z:
        assert "manifest.json" in z.namelist()
