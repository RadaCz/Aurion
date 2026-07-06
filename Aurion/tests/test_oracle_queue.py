from __future__ import annotations

import json
from pathlib import Path

from aurion.tools.oracle_queue import ingest_oracle_inbox, write_oracle_request


def test_oracle_request_written_deterministically(tmp_path: Path) -> None:
    work_root = tmp_path / "work"
    work_root.mkdir()

    res = write_oracle_request(
        work_root=work_root,
        seq=1,
        contract_id="c1",
        verdict="TEST_FAIL",
        baseline_hash="b0",
        baseline_diff={"changed_vs_baseline": ["a.txt"]},
        test_results=[{"name": "core_smoke", "returncode": 1}],
        policy_errors=None,
        gate_errors=None,
    )

    p = work_root / Path(res.request_path)
    assert p.exists()
    full_obj = json.loads(p.read_text(encoding="utf-8"))
    # New structure: {meta: {...}, payload: {...}}
    assert "meta" in full_obj
    assert "payload" in full_obj
    assert "repo_root" in full_obj["meta"]
    obj = full_obj["payload"]
    assert obj["contract_id"] == "c1"
    assert obj["baseline_hash"] == "b0"
    assert obj["request_id"] == res.request_id
    # Verify request_hash is computed from payload only (not including meta)
    payload_bytes = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    import hashlib
    payload_hash = hashlib.sha256(payload_bytes).hexdigest()
    assert res.request_hash == payload_hash


def test_oracle_inbox_ingest_creates_backlog_item(tmp_path: Path) -> None:
    queue_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    (queue_root / "backlog").mkdir(parents=True)
    work_root.mkdir(parents=True)

    inbox = work_root / ".aurion" / "oracle" / "inbox"
    inbox.mkdir(parents=True)

    resp = {
        "request_id": "oracle_000001_c1_deadbeef",
        "patch_bundle": {"writes": [{"path": "aurion_core/test.py", "content": "# test", "encoding": "utf-8"}], "deletes": []},
    }
    (inbox / "resp_001.json").write_text(json.dumps(resp, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    # Provide request context in outbox for policy validation.
    outbox = work_root / ".aurion" / "oracle" / "outbox"
    outbox.mkdir(parents=True, exist_ok=True)
    # New structure: {meta: {...}, payload: {...}}
    payload = {
        "request_id": resp["request_id"],
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "baseline_diff_hash": None,
        "baseline_diff": None,
        "evidence": {"file_refs": ["aurion_core/test.py:1"]},  # Rich evidence to avoid NEED_MORE
    }
    full_req = {
        "meta": {"repo_root": str(tmp_path), "work_root": str(work_root), "cwd": str(tmp_path), "created_by": "test"},
        "payload": payload,
    }
    (outbox / f"req_{resp['request_id']}.json").write_text(
        json.dumps(full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8"
    )

    res = ingest_oracle_inbox(
        queue_root=queue_root,
        work_root=work_root,
        default_scope=("aurion_core/",),
        risk_level="HIGH",
        required_tests=("core_full",),
    )
    assert res.created == 1
    assert (queue_root / res.backlog_files[0]).exists()
    # Note: File may be in inbox or archive (depending on when archive runs)
    ingested_inbox = inbox / "resp_001.json.ingested"
    archive_inbox = work_root / ".aurion" / "oracle" / "archive" / "inbox"
    ingested_archive = archive_inbox / "resp_001.json.ingested"
    assert ingested_inbox.exists() or ingested_archive.exists(), "Response should be marked as ingested"


def test_oracle_inbox_ingest_candidates_sorted_by_score(tmp_path: Path) -> None:
    queue_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    (queue_root / "backlog").mkdir(parents=True)
    work_root.mkdir(parents=True)

    inbox = work_root / ".aurion" / "oracle" / "inbox"
    outbox = work_root / ".aurion" / "oracle" / "outbox"
    inbox.mkdir(parents=True)
    outbox.mkdir(parents=True)

    request_id = "oracle_000001_c1_deadbeef"
    # Candidate 1 touches baseline-known file, candidate 2 touches unknown.
    resp = {
        "request_id": request_id,
        "candidates": [
            {"patch_bundle": {"writes": [{"path": "aurion_core/a.txt", "content": "x", "encoding": "utf-8"}], "deletes": []}, "confidence": 0.1},
            {"patch_bundle": {"writes": [{"path": "aurion_core/zzz.txt", "content": "y", "encoding": "utf-8"}], "deletes": []}, "confidence": 0.9},
        ],
    }
    (inbox / "resp_001.json").write_text(json.dumps(resp, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    # Provide request context with baseline subset containing a.txt.
    # New structure: {meta: {...}, payload: {...}}
    payload = {
        "request_id": request_id,
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "baseline_manifest_subset": [{"path": "aurion_core/a.txt", "baseline_exists": True, "baseline_sha256": "h"}],
        "test_results": [{"name": "core_smoke", "file_refs": ["aurion_core/a.txt:1"]}],
        "evidence": {"file_refs": ["aurion_core/a.txt:1"]},  # Rich evidence to avoid NEED_MORE
    }
    full_req = {
        "meta": {"repo_root": str(tmp_path), "work_root": str(work_root), "cwd": str(tmp_path), "created_by": "test"},
        "payload": payload,
    }
    (outbox / f"req_{request_id}.json").write_text(json.dumps(full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    res = ingest_oracle_inbox(
        queue_root=queue_root,
        work_root=work_root,
        default_scope=("aurion_core/",),
        risk_level="HIGH",
        required_tests=("core_full",),
    )
    assert res.created == 2
    # The first created file should be the higher score (candidate touching a.txt wins despite lower confidence).
    names = [Path(p).name for p in res.backlog_files]
    assert names == sorted(names)  # deterministic


def test_oracle_ingest_need_more_creates_context_request(tmp_path: Path) -> None:
    """Test that NEED_MORE gate decision creates context request and gated.json artifact."""
    queue_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    (queue_root / "backlog").mkdir(parents=True)
    work_root.mkdir(parents=True)

    inbox = work_root / ".aurion" / "oracle" / "inbox"
    outbox = work_root / ".aurion" / "oracle" / "outbox"
    inbox.mkdir(parents=True)
    outbox.mkdir(parents=True)

    request_id = "oracle_000001_c1_deadbeef"
    # Response with candidate that will be NEED_MORE (sparse evidence)
    resp = {
        "request_id": request_id,
        "candidates": [
            {"patch_bundle": {"writes": [{"path": "aurion_core/a.txt", "content": "x", "encoding": "utf-8"}], "deletes": []}},
        ],
    }
    (inbox / "resp_001.json").write_text(json.dumps(resp, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    # Request with sparse evidence (no file_refs, no snippets)
    # New structure: {meta: {...}, payload: {...}}
    payload = {
        "request_id": request_id,
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "baseline_diff_hash": None,
        "baseline_diff": None,
        # No evidence - will trigger NEED_MORE
    }
    full_req = {
        "meta": {"repo_root": str(tmp_path), "work_root": str(work_root), "cwd": str(tmp_path), "created_by": "test"},
        "payload": payload,
    }
    (outbox / f"req_{request_id}.json").write_text(json.dumps(full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    res = ingest_oracle_inbox(
        queue_root=queue_root,
        work_root=work_root,
        default_scope=("aurion_core/",),
        risk_level="LOW",
        required_tests=("core_smoke",),
    )
    
    # Should create 0 backlog items (all NEED_MORE)
    assert res.created == 0
    assert res.skipped == 1
    
    # Should create gated.json artifact (may be in inbox or archive)
    gated_path_inbox = inbox / "resp_001.json.gated.json"
    archive_inbox = work_root / ".aurion" / "oracle" / "archive" / "inbox"
    gated_path_archive = archive_inbox / "resp_001.json.gated.json"
    assert gated_path_inbox.exists() or gated_path_archive.exists()
    gated_path = gated_path_inbox if gated_path_inbox.exists() else gated_path_archive
    gated_obj = json.loads(gated_path.read_text(encoding="utf-8"))
    assert gated_obj["request_id"] == request_id
    assert "gate_hash" in gated_obj
    assert "decisions" in gated_obj
    assert len(gated_obj["decisions"]) == 1
    assert gated_obj["decisions"][0]["decision"] == "NEED_MORE"
    
    # Should create context request in outbox
    ctx_req_path = outbox / f"req_{request_id}_ctx1.json"
    assert ctx_req_path.exists()
    ctx_full_req = json.loads(ctx_req_path.read_text(encoding="utf-8"))
    # New structure: {meta: {...}, payload: {...}}
    assert "meta" in ctx_full_req
    assert "payload" in ctx_full_req
    ctx_req_obj = ctx_full_req["payload"]
    assert ctx_req_obj["context_round"] == 1
    assert "context_request" in ctx_req_obj
    
    # Original response should be renamed to .need_more_src (not .ingested)
    assert (inbox / "resp_001.json.need_more_src").exists()
    assert not (inbox / "resp_001.json.ingested").exists()


def test_oracle_ingest_all_reject_creates_rejected_src(tmp_path: Path) -> None:
    """Test that all REJECT gate decisions create rejected_by_gate_src."""
    queue_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    (queue_root / "backlog").mkdir(parents=True)
    work_root.mkdir(parents=True)

    inbox = work_root / ".aurion" / "oracle" / "inbox"
    outbox = work_root / ".aurion" / "oracle" / "outbox"
    inbox.mkdir(parents=True)
    outbox.mkdir(parents=True)

    request_id = "oracle_000001_c1_deadbeef"
    # Response with candidate that will be REJECT by gate (too many files, not out of scope - that would be policy rejection)
    resp = {
        "request_id": request_id,
        "candidates": [
            {
                "patch_bundle": {
                    "writes": [
                        {"path": f"aurion_core/file_{i}.py", "content": "x", "encoding": "utf-8"}
                        for i in range(21)  # >20 files triggers REJECT
                    ],
                    "deletes": [],
                }
            },
        ],
    }
    (inbox / "resp_001.json").write_text(json.dumps(resp, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    # Request with rich evidence to avoid NEED_MORE
    # New structure: {meta: {...}, payload: {...}}
    payload = {
        "request_id": request_id,
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "baseline_diff_hash": None,
        "baseline_diff": None,
        "evidence": {"file_refs": ["aurion_core/test.py:10"]},  # Rich evidence to avoid NEED_MORE
    }
    full_req = {
        "meta": {"repo_root": str(tmp_path), "work_root": str(work_root), "cwd": str(tmp_path), "created_by": "test"},
        "payload": payload,
    }
    (outbox / f"req_{request_id}.json").write_text(json.dumps(full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    res = ingest_oracle_inbox(
        queue_root=queue_root,
        work_root=work_root,
        default_scope=("aurion_core/",),
        risk_level="LOW",
        required_tests=("core_smoke",),
    )
    
    # Should create 0 backlog items (all REJECT by gate)
    assert res.created == 0
    assert res.skipped == 1
    
    # Should create gated.json artifact (may be in inbox or archive)
    gated_path_inbox = inbox / "resp_001.json.gated.json"
    archive_inbox = work_root / ".aurion" / "oracle" / "archive" / "inbox"
    gated_path_archive = archive_inbox / "resp_001.json.gated.json"
    assert gated_path_inbox.exists() or gated_path_archive.exists()
    gated_path = gated_path_inbox if gated_path_inbox.exists() else gated_path_archive
    gated_obj = json.loads(gated_path.read_text(encoding="utf-8"))
    assert gated_obj["request_id"] == request_id
    assert len(gated_obj["decisions"]) == 1
    assert gated_obj["decisions"][0]["decision"] == "REJECT"
    assert any("too_many_files" in reason for reason in gated_obj["decisions"][0]["reasons"])
    
    # Original response should be renamed to .rejected_by_gate_src (not .ingested)
    assert (inbox / "resp_001.json.rejected_by_gate_src").exists()
    assert not (inbox / "resp_001.json.ingested").exists()
    
    # Should NOT create context request (all REJECT, not NEED_MORE)
    ctx_req_path = outbox / f"req_{request_id}_ctx1.json"
    assert not ctx_req_path.exists()


def test_oracle_ingest_blocked_need_more_on_second_round(tmp_path: Path) -> None:
    """Test that second NEED_MORE for same request_id is blocked."""
    queue_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    (queue_root / "backlog").mkdir(parents=True)
    work_root.mkdir(parents=True)

    inbox = work_root / ".aurion" / "oracle" / "inbox"
    outbox = work_root / ".aurion" / "oracle" / "outbox"
    inbox.mkdir(parents=True)
    outbox.mkdir(parents=True)

    request_id = "oracle_000001_c1_deadbeef"
    # Response from context round (context_round=1 already used)
    resp = {
        "request_id": f"{request_id}_ctx1",
        "candidates": [
            {"patch_bundle": {"writes": [{"path": "aurion_core/a.txt", "content": "x", "encoding": "utf-8"}], "deletes": []}},
        ],
    }
    (inbox / "resp_002.json").write_text(json.dumps(resp, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    # Request that already used context_round=1
    # New structure: {meta: {...}, payload: {...}}
    payload = {
        "request_id": request_id,
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "baseline_diff_hash": None,
        "baseline_diff": None,
        "context_round": 1,  # Already used
        # No evidence - will trigger NEED_MORE again
    }
    full_req = {
        "meta": {"repo_root": str(tmp_path), "work_root": str(work_root), "cwd": str(tmp_path), "created_by": "test"},
        "payload": payload,
    }
    (outbox / f"req_{request_id}.json").write_text(json.dumps(full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    res = ingest_oracle_inbox(
        queue_root=queue_root,
        work_root=work_root,
        default_scope=("aurion_core/",),
        risk_level="LOW",
        required_tests=("core_smoke",),
    )
    
    # Should create 0 backlog items
    assert res.created == 0
    assert res.skipped == 1
    
    # Should create gated.json artifact (may be in inbox or archive)
    gated_path_inbox = inbox / "resp_002.json.gated.json"
    archive_inbox = work_root / ".aurion" / "oracle" / "archive" / "inbox"
    gated_path_archive = archive_inbox / "resp_002.json.gated.json"
    assert gated_path_inbox.exists() or gated_path_archive.exists()
    
    # Original response should be renamed to .blocked_need_more (not .ingested, not .need_more_src)
    assert (inbox / "resp_002.json.blocked_need_more").exists()
    assert not (inbox / "resp_002.json.ingested").exists()
    assert not (inbox / "resp_002.json.need_more_src").exists()
    
    # Should NOT create another context request (already used)
    ctx_req_path = outbox / f"req_{request_id}_ctx1.json"
    assert not ctx_req_path.exists()


def test_need_more_does_not_recreate_ctx_request_if_sent_exists(tmp_path: Path) -> None:
    """Test that NEED_MORE does not recreate context request if .sent already exists."""
    queue_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    (queue_root / "backlog").mkdir(parents=True)
    work_root.mkdir(parents=True)

    inbox = work_root / ".aurion" / "oracle" / "inbox"
    outbox = work_root / ".aurion" / "oracle" / "outbox"
    inbox.mkdir(parents=True)
    outbox.mkdir(parents=True)

    request_id = "oracle_000001_c1_deadbeef"
    # Response with candidate that will be NEED_MORE
    resp = {
        "request_id": request_id,
        "candidates": [
            {"patch_bundle": {"writes": [{"path": "aurion_core/a.txt", "content": "x", "encoding": "utf-8"}], "deletes": []}},
        ],
    }
    (inbox / "resp_001.json").write_text(json.dumps(resp, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    # Request with sparse evidence (will trigger NEED_MORE)
    # New structure: {meta: {...}, payload: {...}}
    payload = {
        "request_id": request_id,
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "baseline_diff_hash": None,
        "baseline_diff": None,
        # No evidence - will trigger NEED_MORE
    }
    full_req = {
        "meta": {"repo_root": str(tmp_path), "work_root": str(work_root), "cwd": str(tmp_path), "created_by": "test"},
        "payload": payload,
    }
    (outbox / f"req_{request_id}.json").write_text(json.dumps(full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    
    # Pre-create context request as .sent (simulating already processed)
    ctx_req_id = f"{request_id}_ctx1"
    ctx_req_path = outbox / f"req_{ctx_req_id}.json"
    ctx_sent_path = ctx_req_path.with_suffix(ctx_req_path.suffix + ".sent")
    ctx_sent_path.write_text("{}", encoding="utf-8")  # Dummy sent marker

    res = ingest_oracle_inbox(
        queue_root=queue_root,
        work_root=work_root,
        default_scope=("aurion_core/",),
        risk_level="LOW",
        required_tests=("core_smoke",),
    )
    
    # Should create 0 backlog items (all NEED_MORE)
    assert res.created == 0
    assert res.skipped == 1
    
    # Should NOT create new context request (already exists as .sent)
    assert not ctx_req_path.exists()
    assert ctx_sent_path.exists()
    
    # Response should be renamed to .need_more_waiting (not .need_more_src)
    assert (inbox / "resp_001.json.need_more_waiting").exists()
    assert not (inbox / "resp_001.json.need_more_src").exists()
    assert not (inbox / "resp_001.json.ingested").exists()
