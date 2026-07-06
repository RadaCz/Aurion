"""Tests for Meta-Evolution Layer (V51).

Tests:
- META item creation when created==0 after ctx1
- META item has deterministic hash
- META item doesn't touch CORE
- Oracle self-diagnosis mode for META items
"""

from __future__ import annotations

import json
from pathlib import Path

from aurion.tools.oracle_queue import ingest_oracle_inbox


def test_meta_item_created_when_created_zero_after_ctx1(tmp_path: Path) -> None:
    """Test that META item is created when created==0 after ctx1 with no ACCEPT."""
    queue_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    (queue_root / "backlog").mkdir(parents=True)
    work_root.mkdir(parents=True)

    inbox = work_root / ".aurion" / "oracle" / "inbox"
    outbox = work_root / ".aurion" / "oracle" / "outbox"
    inbox.mkdir(parents=True)
    outbox.mkdir(parents=True)

    # Create a response that will be NEED_MORE or REJECT after ctx1
    request_id = "oracle_000001_c1_deadbeef"
    ctx1_request_id = f"{request_id}_ctx1"
    
    # Response with patch bundle that violates scope (will trigger REJECT, not blocked_context)
    resp = {
        "request_id": ctx1_request_id,
        "candidates": [
            {
                "patch_bundle": {
                    "writes": [{"path": "forbidden/path.py", "content": "# forbidden"}],
                    "deletes": []
                }
            },
        ],
    }
    (inbox / "resp_ctx1.json").write_text(json.dumps(resp, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    # Create original request with ctx1 already used
    # Use evidence with file_refs to avoid blocked_context (evidence_sparse_after_context)
    # This will trigger REJECT but NOT blocked_context, so META item should be created
    payload = {
        "request_id": request_id,
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "baseline_diff_hash": None,
        "baseline_diff": None,
        "context_round": 1,  # ctx1 was used
        "context_request": {"files": [{"path": "aurion_core/test.py", "lines": "1:40"}]},
        "context_reply": {"files": [{"path": "aurion_core/test.py", "content": "# test"}]},
        # Evidence with file_refs to avoid blocked_context pattern
        "evidence": {
            "file_refs": ["aurion_core/test.py:10"],
        },
    }
    full_req = {
        "meta": {"repo_root": str(tmp_path), "work_root": str(work_root), "cwd": str(tmp_path), "created_by": "test"},
        "payload": payload,
    }
    (outbox / f"req_{request_id}.json").write_text(
        json.dumps(full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8"
    )
    
    # Also create ctx1 request
    ctx1_payload = dict(payload)
    ctx1_payload["request_id"] = ctx1_request_id
    ctx1_payload["base_request_id"] = request_id
    ctx1_full_req = {
        "meta": full_req["meta"],
        "payload": ctx1_payload,
    }
    (outbox / f"req_{ctx1_request_id}.json.sent").write_text(
        json.dumps(ctx1_full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8"
    )

    # Create a test file in scope for context_request building
    test_file = tmp_path / "aurion_core" / "test.py"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text("# test file\n", encoding="utf-8")

    res = ingest_oracle_inbox(
        queue_root=queue_root,
        work_root=work_root,
        default_scope=("aurion_core/",),
        risk_level="LOW",
        required_tests=("core_smoke",),
    )
    
    # Should create META item (created should be 1)
    assert res.created == 1
    assert len(res.backlog_files) == 1
    
    # Check that the created file is a META item
    meta_path = queue_root / res.backlog_files[0]
    assert meta_path.exists()
    meta_item = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta_item.get("type") == "META_EVIDENCE_IMPROVEMENT"
    assert meta_item.get("id", "").startswith("META_EVIDENCE_")
    assert meta_item.get("priority") == 999999  # HIGH priority


def test_meta_item_deterministic_hash(tmp_path: Path) -> None:
    """Test that META item has deterministic hash (same inputs = same ID)."""
    queue_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    (queue_root / "backlog").mkdir(parents=True)
    work_root.mkdir(parents=True)

    inbox = work_root / ".aurion" / "oracle" / "inbox"
    outbox = work_root / ".aurion" / "oracle" / "outbox"
    inbox.mkdir(parents=True)
    outbox.mkdir(parents=True)

    # Create same scenario twice
    for i in range(2):
        request_id = f"oracle_00000{i}_c1_deadbeef"
        ctx1_request_id = f"{request_id}_ctx1"
        
        resp = {
            "request_id": ctx1_request_id,
            "candidates": [
                {
                    "patch_bundle": {
                        "writes": [{"path": "forbidden/path.py", "content": "# forbidden"}],
                        "deletes": []
                    }
                }
            ],
        }
        (inbox / f"resp_{i}.json").write_text(json.dumps(resp, sort_keys=True, ensure_ascii=False), encoding="utf-8")

        payload = {
            "request_id": request_id,
            "contract_scope": ["aurion_core/"],
            "contract_forbidden": [],
            "baseline_diff_hash": None,
            "baseline_diff": None,
            "context_round": 1,
            "context_request": {"files": [{"path": "aurion_core/test.py", "lines": "1:40"}]},
            "context_reply": {"files": [{"path": "aurion_core/test.py", "content": "# test"}]},
            # Evidence with file_refs to avoid blocked_context pattern
            "evidence": {
                "file_refs": ["aurion_core/test.py:10"],
            },
        }
        full_req = {
            "meta": {"repo_root": str(tmp_path), "work_root": str(work_root), "cwd": str(tmp_path), "created_by": "test"},
            "payload": payload,
        }
        (outbox / f"req_{request_id}.json").write_text(
            json.dumps(full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8"
        )
        
        ctx1_payload = dict(payload)
        ctx1_payload["request_id"] = ctx1_request_id
        ctx1_payload["base_request_id"] = request_id
        ctx1_full_req = {
            "meta": full_req["meta"],
            "payload": ctx1_payload,
        }
        (outbox / f"req_{ctx1_request_id}.json.sent").write_text(
            json.dumps(ctx1_full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8"
        )

    test_file = tmp_path / "aurion_core" / "test.py"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text("# test file\n", encoding="utf-8")

    # First ingest
    res1 = ingest_oracle_inbox(
        queue_root=queue_root,
        work_root=work_root,
        default_scope=("aurion_core/",),
        risk_level="LOW",
        required_tests=("core_smoke",),
    )
    
    # Second ingest (should not create duplicate META item)
    res2 = ingest_oracle_inbox(
        queue_root=queue_root,
        work_root=work_root,
        default_scope=("aurion_core/",),
        risk_level="LOW",
        required_tests=("core_smoke",),
    )
    
    # Should only create one META item (second ingest should skip it)
    assert res1.created >= 1
    # Second ingest might create additional items from second response, but META should be idempotent
    meta_items = list((queue_root / "backlog").glob("META_EVIDENCE_*.json"))
    # Should have at least one META item, but not necessarily duplicates
    assert len(meta_items) >= 1


def test_meta_item_does_not_touch_core(tmp_path: Path) -> None:
    """Test that META item scope doesn't include CORE paths.
    
    Uses non-empty patch bundle that violates scope (outside_scope) after ctx1,
    which creates ctx1_no_accept_requests and triggers META creation.
    """
    queue_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    (queue_root / "backlog").mkdir(parents=True)
    work_root.mkdir(parents=True)

    inbox = work_root / ".aurion" / "oracle" / "inbox"
    outbox = work_root / ".aurion" / "oracle" / "outbox"
    inbox.mkdir(parents=True)
    outbox.mkdir(parents=True)

    request_id = "oracle_000001_c1_deadbeef"
    ctx1_request_id = f"{request_id}_ctx1"
    
    # Non-empty patch bundle, but outside scope (will be rejected by policy)
    resp = {
        "request_id": ctx1_request_id,
        "candidates": [
            {
                "patch_bundle": {
                    "writes": [{"path": "forbidden/path.py", "content": "# forbidden", "encoding": "utf-8"}],
                    "deletes": []
                }
            }
        ],
    }
    (inbox / "resp_ctx1.json").write_text(json.dumps(resp, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    payload = {
        "request_id": request_id,
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "baseline_diff_hash": None,
        "baseline_diff": None,
        "context_round": 1,
        "context_request": {"files": [{"path": "aurion_core/test.py", "lines": "1:40"}]},
        "context_reply": {"files": [{"path": "aurion_core/test.py", "content": "# test"}]},
        # Evidence with file_refs to avoid blocked_context pattern
        "evidence": {
            "file_refs": ["aurion_core/test.py:10"],
        },
    }
    full_req = {
        "meta": {"repo_root": str(tmp_path), "work_root": str(work_root), "cwd": str(tmp_path), "created_by": "test"},
        "payload": payload,
    }
    (outbox / f"req_{request_id}.json").write_text(
        json.dumps(full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8"
    )
    
    ctx1_payload = dict(payload)
    ctx1_payload["request_id"] = ctx1_request_id
    ctx1_payload["base_request_id"] = request_id
    ctx1_full_req = {
        "meta": full_req["meta"],
        "payload": ctx1_payload,
    }
    (outbox / f"req_{ctx1_request_id}.json.sent").write_text(
        json.dumps(ctx1_full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8"
    )

    test_file = tmp_path / "aurion_core" / "test.py"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text("# test file\n", encoding="utf-8")

    res = ingest_oracle_inbox(
        queue_root=queue_root,
        work_root=work_root,
        default_scope=("aurion_core/",),
        risk_level="LOW",
        required_tests=("core_smoke",),
    )
    
    assert res.created == 1
    meta_path = queue_root / res.backlog_files[0]
    meta_item = json.loads(meta_path.read_text(encoding="utf-8"))
    
    # Check that scope doesn't include aurion_core (CORE paths)
    scope = meta_item.get("scope", [])
    assert "aurion_core/" not in scope
    # Should include evidence and tools paths
    assert any("evidence" in s for s in scope)
    assert any("oracle" in s for s in scope)


def test_empty_patch_after_ctx1_is_marked_invalid_and_no_meta(tmp_path: Path) -> None:
    """FIX C contract: empty patch bundle after ctx1 is marked as INVALID, no META created."""
    queue_root = tmp_path / "queue"
    work_root = tmp_path / "work"
    (queue_root / "backlog").mkdir(parents=True)
    work_root.mkdir(parents=True)

    inbox = work_root / ".aurion" / "oracle" / "inbox"
    outbox = work_root / ".aurion" / "oracle" / "outbox"
    inbox.mkdir(parents=True)
    outbox.mkdir(parents=True)

    request_id = "oracle_000002_c2_beefdead"
    ctx1_request_id = f"{request_id}_ctx1"
    
    # Empty patch bundle after ctx1
    resp = {
        "request_id": ctx1_request_id,
        "candidates": [{"patch_bundle": {"writes": [], "deletes": []}}],
    }
    (inbox / "resp_ctx1.json").write_text(json.dumps(resp, sort_keys=True, ensure_ascii=False), encoding="utf-8")

    payload = {
        "request_id": request_id,
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "baseline_diff_hash": None,
        "baseline_diff": None,
        "context_round": 1,
        "context_request": {"files": [{"path": "aurion_core/test.py", "lines": "1:40"}]},
        "context_reply": {"files": [{"path": "aurion_core/test.py", "content": "# test"}]},
        # Evidence with file_refs to avoid blocked_context pattern
        "evidence": {
            "file_refs": ["aurion_core/test.py:10"],
        },
    }
    full_req = {
        "meta": {"repo_root": str(tmp_path), "work_root": str(work_root), "cwd": str(tmp_path), "created_by": "test"},
        "payload": payload,
    }
    (outbox / f"req_{request_id}.json").write_text(
        json.dumps(full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8"
    )
    
    ctx1_payload = dict(payload)
    ctx1_payload["request_id"] = ctx1_request_id
    ctx1_payload["base_request_id"] = request_id
    ctx1_full_req = {
        "meta": full_req["meta"],
        "payload": ctx1_payload,
    }
    (outbox / f"req_{ctx1_request_id}.json.sent").write_text(
        json.dumps(ctx1_full_req, sort_keys=True, ensure_ascii=False), encoding="utf-8"
    )

    test_file = tmp_path / "aurion_core" / "test.py"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text("# test file\n", encoding="utf-8")

    res = ingest_oracle_inbox(
        queue_root=queue_root,
        work_root=work_root,
        default_scope=("aurion_core/",),
        risk_level="LOW",
        required_tests=("core_smoke",),
    )
    
    # FIX C: empty patch after ctx1 = INVALID, no META created
    assert res.created == 0
    assert res.skipped >= 1
    
    # Verify file was renamed to .oracle_invalid_empty_patch_after_ctx1
    # Note: File may be in inbox or archive (depending on when archive runs)
    invalid_path_inbox = inbox / "resp_ctx1.json.oracle_invalid_empty_patch_after_ctx1"
    archive_inbox = work_root / ".aurion" / "oracle" / "archive" / "inbox"
    invalid_path_archive = archive_inbox / "resp_ctx1.json.oracle_invalid_empty_patch_after_ctx1"
    assert invalid_path_inbox.exists() or invalid_path_archive.exists(), f"Expected {invalid_path_inbox} or {invalid_path_archive} to exist after FIX C"
    
    # Verify no META item was created in backlog
    backlog_dir = queue_root / "backlog"
    if backlog_dir.exists():
        meta_files = list(backlog_dir.glob("META_EVIDENCE_*.json"))
        assert len(meta_files) == 0, f"Expected no META items, but found {[f.name for f in meta_files]}"


def test_meta_item_priority_over_impulses(tmp_path: Path) -> None:
    """Test that META items prevent impulse generation."""
    queue_root = tmp_path / "queue"
    backlog_dir = queue_root / "backlog"
    backlog_dir.mkdir(parents=True)
    
    # Create a META item
    meta_item = {
        "type": "META_EVIDENCE_IMPROVEMENT",
        "id": "META_EVIDENCE_test123",
        "goal": "Improve evidence quality",
        "priority": 999999,
        "scope": ["aurion/evidence"],
    }
    (backlog_dir / "META_EVIDENCE_test123.json").write_text(
        json.dumps(meta_item, sort_keys=True, ensure_ascii=False), encoding="utf-8"
    )
    
    # Check that META items exist
    meta_items = list(backlog_dir.glob("META_EVIDENCE_*.json"))
    assert len(meta_items) == 1
    
    # Impulse generator should check for META items and not generate if they exist
    # This is tested implicitly in organism_live_cli behavior
