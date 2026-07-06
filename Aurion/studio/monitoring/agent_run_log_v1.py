"""Agent run log V1 (AGENT_SERVICE_MVP).

Append-only, auditable run log for agent runs.

Storage:
- `.aurion/logs/agent_runs.jsonl`            append-only JSONL (one record per attempt)
- `.aurion/status/agent_runs/<run_id>.json`  atomic run-state marker
- `.aurion/status/agent_run_seq.json`        monotonic logical sequence counter

Determinism rules (repo-wide): no wall-clock timestamps. `started_at` /
`finished_at` are logical monotonic sequence numbers, not time.

Run marker lifecycle (A1.1 authority hardening):

    (none) --claim_run--> CLAIMED --commit_run_record--> COMMITTED
                          CLAIMED --commit_run_record--> FAILED
    CLAIMED (stale crash) --reclaim_run--> CLAIMED(attempt+1)
    FAILED  (retryable)   --reclaim_run--> CLAIMED(attempt+1)

- claim_run creates the marker with O_EXCL BEFORE any side effects, so exactly
  one worker owns a run_id; losers must not touch outputs or the log.
- COMMITTED is terminal and immutable: the stored result is served verbatim.
- FAILED marks a completed-but-failed attempt; it may be reclaimed for a
  deterministic retry (each attempt appends its own audit record).
- A stale CLAIMED marker without an in-process owner is crash debris; it is
  recovered via reclaim_run (deterministic, idempotent), so a *valid* marker
  without a result can never permanently block an order.
- Reads never mutate state.

Persistence rules (A1.2 deterministic persistence closure):
- all marker / sequence / log operations run under the shared per-workdir
  lock (studio/persistence/locks_v1.py); reads and atomic replaces can no
  longer race in-process, so there is NO wall-clock retry anywhere
- a malformed or unreadable marker is reported as state MALFORMED and fails
  closed (reason code `run_marker_malformed`); it is never auto-interpreted
  as stale CLAIMED (that would allow a duplicate execution) nor as COMMITTED
  (that would serve an unverified result); operator intervention is the only
  recovery for corrupted authority bytes
- a malformed sequence store raises MalformedAuthorityState instead of
  silently resetting the counter to 0
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps
from studio.persistence.locks_v1 import (
    MalformedAuthorityState,
    append_line,
    read_json,
    read_status,
    workdir_lock,
    write_atomic_text,
)

RUN_LOG_SCHEMA_ID = "agent_run_log_v1"

VERDICTS = (
    "AGENT_RUN_PASS",
    "AGENT_RUN_ESCALATED",
    "AGENT_RUN_FAILED",
    "AGENT_RUN_BLOCKED_INPUT",
)

APPROVAL_STATES = ("human_approval_required", "approved", "not_required")

# Customer projection whitelist: only these keys may leave the server.
CUSTOMER_SAFE_KEYS = (
    "run_id",
    "order_id",
    "agent_id",
    "verdict",
    "approval_state",
    "escalations",
    "steps_completed",
    "outputs_created",
    "inputs_present",
)


def run_log_path(workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "logs", "agent_runs.jsonl")


def _marker_path(workdir: str, run_id: str) -> str:
    return os.path.join(workdir, ".aurion", "status", "agent_runs", f"{run_id}.json")


def _seq_path(workdir: str) -> str:
    return os.path.join(workdir, ".aurion", "status", "agent_run_seq.json")


def next_run_seq(workdir: str) -> int:
    """Monotonic logical sequence (no time). Same pattern as the trust audit
    counter. The whole read-increment-write runs under the workdir lock, so
    concurrent callers always receive unique values.

    A malformed sequence store raises MalformedAuthorityState — silently
    resetting to 0 would reorder the audit trail.
    """
    p = _seq_path(workdir)
    with workdir_lock(workdir):
        res = read_json(workdir, p)
        if res["status"] == read_status.MALFORMED:
            raise MalformedAuthorityState("run_seq_malformed")
        n = 0
        if res["status"] == read_status.OK:
            v = res["obj"].get("seq")
            if isinstance(v, int) and v >= 0:
                n = int(v)
            else:
                raise MalformedAuthorityState("run_seq_malformed")
        n2 = n + 1
        write_atomic_text(workdir, p, canonical_dumps({"seq": n2}))
        return n2


RUN_STATE_CLAIMED = "CLAIMED"
RUN_STATE_COMMITTED = "COMMITTED"
RUN_STATE_FAILED = "FAILED"
RUN_STATE_MALFORMED = "MALFORMED"

RC_MARKER_MALFORMED = "run_marker_malformed"


def read_run_marker(workdir: str, run_id: str) -> Optional[Dict[str, Any]]:
    """Read the run-state marker. Read-only; returns None when absent.

    Under the workdir lock a read can never race an in-process atomic settle,
    so a parse failure means the bytes are genuinely malformed. A malformed
    marker is reported as state MALFORMED — never guessed to be CLAIMED
    (duplicate execution) or COMMITTED (unverified result); callers fail
    closed with `run_marker_malformed`.
    """
    p = _marker_path(workdir, str(run_id or ""))
    res = read_json(workdir, p)
    if res["status"] == read_status.MISSING:
        return None
    if res["status"] == read_status.MALFORMED:
        return {"run_id": str(run_id), "state": RUN_STATE_MALFORMED, "attempt": 0}
    obj = res["obj"]
    state = str(obj.get("state") or "")
    if state not in (RUN_STATE_CLAIMED, RUN_STATE_COMMITTED, RUN_STATE_FAILED):
        if obj.get("claimed") is True:
            # Legacy A1 marker ({"claimed": true}); it was written together
            # with a committed log record, so map it to COMMITTED.
            state = RUN_STATE_COMMITTED
        else:
            return {"run_id": str(run_id), "state": RUN_STATE_MALFORMED, "attempt": 0}
    return {
        "run_id": str(obj.get("run_id") or run_id),
        "state": state,
        "attempt": int(obj.get("attempt") or 1),
    }


def _write_marker(workdir: str, run_id: str, state: str, attempt: int) -> None:
    p = _marker_path(workdir, run_id)
    write_atomic_text(
        workdir, p,
        canonical_dumps({"run_id": run_id, "state": state, "attempt": int(attempt)}) + "\n",
    )


def claim_run(workdir: str, run_id: str) -> bool:
    """Atomically claim a run_id (state CLAIMED). Returns True exactly once.

    O_EXCL file creation stays the cross-process exclusivity primitive; the
    surrounding workdir lock additionally serializes it against in-process
    marker reads/settles. Must be called BEFORE any side effect of the run.
    """
    rid = str(run_id or "")
    if not rid:
        return False
    p = _marker_path(workdir, rid)
    with workdir_lock(workdir):
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        except FileExistsError:
            return False
        except OSError:
            return False
        try:
            os.write(
                fd,
                (canonical_dumps({"run_id": rid, "state": RUN_STATE_CLAIMED, "attempt": 1}) + "\n").encode("utf-8"),
            )
        finally:
            os.close(fd)
        return True


def reclaim_run(workdir: str, run_id: str) -> Dict[str, Any]:
    """Recover a crashed (stale CLAIMED) or FAILED run for a new attempt.

    COMMITTED runs are immutable and never reclaimed; MALFORMED markers fail
    closed (operator recovery only). The caller is responsible for ensuring
    no in-process worker owns the run (the runner keeps an active registry;
    the HTTP server is the single writer per workdir).
    """
    rid = str(run_id or "")
    with workdir_lock(workdir):
        marker = read_run_marker(workdir, rid)
        if marker is None:
            return {"ok": False, "code": "not_claimed", "attempt": 0}
        if marker["state"] == RUN_STATE_COMMITTED:
            return {"ok": False, "code": "already_committed", "attempt": marker["attempt"]}
        if marker["state"] == RUN_STATE_MALFORMED:
            return {"ok": False, "code": RC_MARKER_MALFORMED, "attempt": 0}
        attempt = int(marker["attempt"]) + 1
        try:
            _write_marker(workdir, rid, RUN_STATE_CLAIMED, attempt)
        except OSError:
            return {"ok": False, "code": "write_failed", "attempt": marker["attempt"]}
        return {"ok": True, "code": "", "attempt": attempt}


def commit_run_record(workdir: str, record: Dict[str, Any], *, state: str) -> Dict[str, Any]:
    """Append the attempt record and settle the marker (COMMITTED or FAILED).

    A1.2.1 authority closure: a commit is only legal while HOLDING a live
    claim — the marker must exist and be in state CLAIMED. Every other state
    is rejected with a stable code and leaves both the marker and the JSONL
    log byte-identical:

      MISSING   -> not_claimed          (nobody owns this run)
      MALFORMED -> run_marker_malformed (operator recovery only)
      COMMITTED -> already_committed    (immutable; no second append, ever)
      FAILED    -> reclaim_required     (retry must go through reclaim_run)

    The state check, the append AND the marker settle run under one workdir
    lock, so no reader can observe the log and the marker in a torn
    combination and a double commit can never produce a second log line.
    """
    rid = str(record.get("run_id") or "")
    if not rid or state not in (RUN_STATE_COMMITTED, RUN_STATE_FAILED):
        return {"ok": False, "code": "invalid_commit", "attempt": 0}
    with workdir_lock(workdir):
        marker = read_run_marker(workdir, rid)
        if marker is None:
            return {"ok": False, "code": "not_claimed", "attempt": 0}
        if marker["state"] == RUN_STATE_MALFORMED:
            return {"ok": False, "code": RC_MARKER_MALFORMED, "attempt": 0}
        if marker["state"] == RUN_STATE_COMMITTED:
            return {"ok": False, "code": "already_committed", "attempt": marker["attempt"]}
        if marker["state"] == RUN_STATE_FAILED:
            return {"ok": False, "code": "reclaim_required", "attempt": marker["attempt"]}
        attempt = int(marker["attempt"])
        try:
            append_line(workdir, run_log_path(workdir), canonical_dumps(record))
            _write_marker(workdir, rid, state, attempt)
        except OSError:
            return {"ok": False, "code": "write_failed", "attempt": attempt}
        return {"ok": True, "code": "", "attempt": attempt}


def is_run_recorded(workdir: str, run_id: str) -> bool:
    """True when a run marker exists (any state). Uses the locked marker
    projection, so it can never race an in-flight settle."""
    return read_run_marker(workdir, str(run_id or "")) is not None


def build_run_record(
    *,
    run_id: str,
    order_id: str,
    agent_id: str,
    started_at: int,
    finished_at: int,
    inputs_present: List[str],
    steps_completed: List[str],
    outputs_created: List[str],
    escalations: List[str],
    errors: List[str],
    approval_state: str,
    verdict: str,
) -> Dict[str, Any]:
    if verdict not in VERDICTS:
        raise ValueError("invalid_verdict")
    if approval_state not in APPROVAL_STATES:
        raise ValueError("invalid_approval_state")
    return {
        "schema": RUN_LOG_SCHEMA_ID,
        "run_id": str(run_id),
        "order_id": str(order_id),
        "agent_id": str(agent_id),
        "started_at": int(started_at),
        "finished_at": int(finished_at),
        "inputs_present": sorted(str(x) for x in inputs_present),
        "steps_completed": [str(x) for x in steps_completed],
        "outputs_created": sorted(str(x) for x in outputs_created),
        "escalations": sorted(set(str(x) for x in escalations)),
        "errors": [str(x) for x in errors],
        "approval_state": str(approval_state),
        "verdict": str(verdict),
    }


def append_run_record(workdir: str, record: Dict[str, Any]) -> Dict[str, Any]:
    """Append a run record, claim-then-commit in one call. Idempotent by run_id.

    Compatibility wrapper for callers that do not need the split
    claim/execute/commit lifecycle. Returns {"ok": bool, "duplicate": bool};
    a duplicate run_id never appends a second line and never raises.
    """
    rid = str(record.get("run_id") or "")
    if not rid:
        return {"ok": False, "duplicate": False}
    with workdir_lock(workdir):
        if not claim_run(workdir, rid):
            return {"ok": True, "duplicate": True}
        res = commit_run_record(workdir, record, state=RUN_STATE_COMMITTED)
    if not res.get("ok"):
        return {"ok": False, "duplicate": False}
    return {"ok": True, "duplicate": False}


def read_run_records(workdir: str, *, order_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Read run records (optionally for one order). Read-only, never mutates.

    Held under the workdir lock for the whole read, so a concurrent append
    can never yield a torn/partial record.

    A syntactically broken line fails CLOSED (`run_log_malformed`): silently
    skipping it could hide the latest attempt and resurrect an older run as
    "latest" — e.g. an already superseded PASS becoming deliverable again.
    Lines that parse as JSON objects but carry a different `schema` are
    skipped (forward compatibility), as are blank lines.
    """
    path = run_log_path(workdir)
    out: List[Dict[str, Any]] = []
    with workdir_lock(workdir):
        if not os.path.isfile(path):
            return out
        try:
            with open(path, "r", encoding="utf-8") as f:
                lines = f.readlines()
        except (OSError, UnicodeDecodeError):
            raise MalformedAuthorityState("run_log_malformed")
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            raise MalformedAuthorityState("run_log_malformed")
        if not isinstance(obj, dict):
            raise MalformedAuthorityState("run_log_malformed")
        if obj.get("schema") != RUN_LOG_SCHEMA_ID:
            continue
        if order_id is not None and obj.get("order_id") != str(order_id):
            continue
        out.append(obj)
    return out


def latest_run_record(workdir: str, order_id: str) -> Optional[Dict[str, Any]]:
    recs = read_run_records(workdir, order_id=order_id)
    if not recs:
        return None
    # Highest logical sequence wins; ties resolved by run_id for determinism.
    return sorted(recs, key=lambda r: (int(r.get("finished_at") or 0), str(r.get("run_id"))))[-1]


def customer_projection(record: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Customer-facing view of a run record.

    Whitelist-only: internal error strings and any non-listed fields are never
    exposed. Escalation codes are mapped to safe English labels.
    """
    if not isinstance(record, dict):
        return {"present": False}
    labels = {
        "missing_input": "Waiting for missing client information.",
        "low_confidence": "Needs a human check (low confidence).",
        "ambiguous_scope": "Scope needs clarification with the client.",
        "policy_blocked": "Blocked by policy — requires operator decision.",
        "external_api_failure": "An external service was unavailable.",
        "human_approval_required": "Waiting for human approval.",
    }
    esc_raw = [str(x) for x in (record.get("escalations") or [])]
    out: Dict[str, Any] = {"present": True}
    for k in CUSTOMER_SAFE_KEYS:
        if k == "escalations":
            out["escalations"] = [labels.get(e, "Escalated for human review.") for e in esc_raw]
        elif k in ("steps_completed", "outputs_created", "inputs_present"):
            out[k] = [str(x) for x in (record.get(k) or [])]
        else:
            out[k] = str(record.get(k) or "")
    out["error_count"] = len(record.get("errors") or [])
    return out
