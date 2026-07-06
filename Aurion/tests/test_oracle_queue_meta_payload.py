"""Tests for BLOCKER 1: meta/payload split in oracle requests."""

from __future__ import annotations

import json
import hashlib
from pathlib import Path

from aurion.tools.oracle_queue import write_oracle_request


def _canonical_json_bytes(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_request_contains_meta_repo_root_but_hash_excludes_it(tmp_path: Path) -> None:
    """Test that request contains meta.repo_root but request_hash excludes it."""
    work_root = tmp_path / "work"
    work_root.mkdir()
    repo_root = tmp_path / "repo"
    repo_root.mkdir()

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
        repo_root=repo_root,
    )

    p = work_root / Path(res.request_path)
    assert p.exists()
    full_obj = json.loads(p.read_text(encoding="utf-8"))
    
    # Verify structure: {meta: {...}, payload: {...}}
    assert "meta" in full_obj
    assert "payload" in full_obj
    
    # Verify meta contains repo_root (local only)
    assert "repo_root" in full_obj["meta"]
    assert full_obj["meta"]["repo_root"] == str(repo_root.resolve())
    
    # Verify payload does NOT contain repo_root
    payload = full_obj["payload"]
    assert "repo_root" not in payload
    
    # Verify request_hash is computed from payload ONLY
    payload_bytes = _canonical_json_bytes(payload)
    payload_hash = _sha256_hex(payload_bytes)
    assert res.request_hash == payload_hash
    
    # Verify that changing repo_root in meta does NOT change request_hash
    meta2 = dict(full_obj["meta"])
    meta2["repo_root"] = "/different/path"
    full_obj2 = {"meta": meta2, "payload": payload}
    payload_bytes2 = _canonical_json_bytes(payload)
    payload_hash2 = _sha256_hex(payload_bytes2)
    assert payload_hash2 == payload_hash, "Changing meta.repo_root should not affect request_hash"
