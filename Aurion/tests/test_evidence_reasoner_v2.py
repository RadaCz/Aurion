"""Tests for Evidence Reasoner V2 (V48 upgrades)."""

from __future__ import annotations

from pathlib import Path
import tempfile

from aurion.evidence.reasoner_v2 import (
    gate_candidates_v2,
    build_context_request_for_need_more,
    evidence_needs_context,
    GateResult,
    CandidateDecision,
)


def test_gate_rejects_out_of_scope_candidate() -> None:
    """Test that gate rejects candidates that violate scope policy."""
    req_obj = {
        "request_id": "test_001",
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "evidence": {
            "file_refs": ["aurion_core/test.py:10"],
        },
    }
    
    candidates = [
        {
            "patch_bundle": {
                "writes": [
                    {"path": "studio/test.py", "content": "x", "encoding": "utf-8"}
                ],
                "deletes": [],
            },
        },
    ]
    
    result = gate_candidates_v2(req_obj=req_obj, candidates=candidates)
    
    assert len(result.decisions) == 1
    assert result.decisions[0].decision == "REJECT"
    assert any("outside_scope" in reason for reason in result.decisions[0].reasons)


def test_gate_rejects_forbidden_paths() -> None:
    """Test that gate rejects candidates that touch forbidden paths."""
    req_obj = {
        "request_id": "test_002",
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": ["aurion_core/locked/"],
        "evidence": {
            "file_refs": ["aurion_core/test.py:10"],
        },
    }
    
    candidates = [
        {
            "patch_bundle": {
                "writes": [
                    {"path": "aurion_core/locked/secret.py", "content": "x", "encoding": "utf-8"}
                ],
                "deletes": [],
            },
        },
    ]
    
    result = gate_candidates_v2(req_obj=req_obj, candidates=candidates)
    
    assert len(result.decisions) == 1
    assert result.decisions[0].decision == "REJECT"
    assert any("forbidden" in reason for reason in result.decisions[0].reasons)


def test_gate_rejects_repeated_patch_bundle() -> None:
    """Test that gate rejects repeated patch bundle hashes."""
    req_obj = {
        "request_id": "test_003",
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "evidence": {
            "file_refs": ["aurion_core/test.py:10"],
        },
    }
    
    patch_bundle = {
        "writes": [
            {"path": "aurion_core/test.py", "content": "x", "encoding": "utf-8"}
        ],
        "deletes": [],
    }
    
    candidates = [
        {"patch_bundle": patch_bundle},
        {"patch_bundle": patch_bundle},  # Same bundle
    ]
    
    seen_hashes = set()
    result = gate_candidates_v2(req_obj=req_obj, candidates=candidates, seen_bundle_hashes=seen_hashes)
    
    assert len(result.decisions) == 2
    # First should be ACCEPT, second should be REJECT (repeated)
    assert result.decisions[0].decision == "ACCEPT"
    assert result.decisions[1].decision == "REJECT"
    assert any("repeated_patch_bundle_hash" in reason for reason in result.decisions[1].reasons)


def test_gate_needs_more_for_sparse_evidence() -> None:
    """Test that gate returns NEED_MORE for sparse evidence and always generates context_request."""
    req_obj = {
        "request_id": "test_004",
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        # No evidence
    }
    
    candidates = [
        {
            "patch_bundle": {
                "writes": [
                    {"path": "aurion_core/test.py", "content": "x", "encoding": "utf-8"}
                ],
                "deletes": [],
            },
        },
    ]
    
    result = gate_candidates_v2(req_obj=req_obj, candidates=candidates)
    
    assert len(result.decisions) == 1
    assert result.decisions[0].decision == "NEED_MORE"
    assert any("evidence_sparse" in reason for reason in result.decisions[0].reasons)
    # INVARIANT: NEED_MORE must always have context_request
    assert result.context_request is not None
    assert isinstance(result.context_request, dict)
    assert "files" in result.context_request
    assert "reason" in result.context_request


def test_gate_needs_more_never_outside_scope() -> None:
    """Test that NEED_MORE context_request never includes files outside scope."""
    req_obj = {
        "request_id": "test_011",
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": ["studio/"],
        "evidence": {
            "file_refs": ["studio/test.py:10", "aurion_core/test.py:20"],
        },
    }
    
    candidates = [
        {
            "patch_bundle": {
                "writes": [
                    {"path": "aurion_core/test.py", "content": "x", "encoding": "utf-8"}
                ],
                "deletes": [],
            },
        },
    ]
    
    result = gate_candidates_v2(req_obj=req_obj, candidates=candidates)
    
    # Should be NEED_MORE (or ACCEPT if evidence is sufficient)
    assert len(result.decisions) == 1
    
    # If NEED_MORE, context_request must only include files in scope
    if result.decisions[0].decision == "NEED_MORE":
        assert result.context_request is not None
        files = result.context_request.get("files", [])
        for file_req in files:
            path = file_req.get("path", "")
            # Must be in scope (aurion_core/) and not forbidden
            assert path.startswith("aurion_core/"), f"Context request file {path} is outside scope"
            assert not path.startswith("studio/"), f"Context request file {path} is in forbidden"


def test_gate_needs_more_for_empty_patch_bundle() -> None:
    """Test that gate returns NEED_MORE for empty patch bundle."""
    req_obj = {
        "request_id": "test_005",
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "evidence": {
            "file_refs": ["aurion_core/test.py:10"],
        },
    }
    
    candidates = [
        {
            "patch_bundle": {
                "writes": [],
                "deletes": [],
            },
        },
    ]
    
    result = gate_candidates_v2(req_obj=req_obj, candidates=candidates)
    
    assert len(result.decisions) == 1
    assert result.decisions[0].decision == "NEED_MORE"
    assert any("empty_patch_bundle" in reason for reason in result.decisions[0].reasons)


def test_gate_accepts_valid_candidate() -> None:
    """Test that gate accepts valid candidates."""
    req_obj = {
        "request_id": "test_006",
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "evidence": {
            "file_refs": ["aurion_core/test.py:10"],
        },
    }
    
    candidates = [
        {
            "patch_bundle": {
                "writes": [
                    {"path": "aurion_core/test.py", "content": "x", "encoding": "utf-8"}
                ],
                "deletes": [],
            },
        },
    ]
    
    result = gate_candidates_v2(req_obj=req_obj, candidates=candidates)
    
    assert len(result.decisions) == 1
    assert result.decisions[0].decision == "ACCEPT"
    assert len(result.decisions[0].reasons) == 0


def test_build_context_request_for_need_more() -> None:
    """Test building context request for NEED_MORE."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir)
        # Create test files
        (repo_root / "aurion_core").mkdir(parents=True)
        (repo_root / "aurion_core" / "test.py").write_text("# test file\n" * 150)
        (repo_root / "aurion_core" / "other.py").write_text("# other file\n" * 100)
        
        req_obj = {
            "request_id": "test_007",
            "contract_scope": ["aurion_core/"],
            "evidence": {
                "file_refs": ["aurion_core/test.py:100", "aurion_core/other.py:50"],
            },
        }
        
        ctx_req = build_context_request_for_need_more(req_obj=req_obj, max_files=2, repo_root=repo_root)
        
        assert ctx_req is not None
        assert isinstance(ctx_req, dict)
        assert "files" in ctx_req
        assert "reason" in ctx_req
        assert len(ctx_req["files"]) <= 2
        # BLOCKER 2: files must be non-empty when scope contains existing files
        assert len(ctx_req["files"]) > 0
        
        # Check that line ranges are around the referenced lines
        for file_req in ctx_req["files"]:
            assert "path" in file_req
            assert "lines" in file_req
            lines_str = file_req["lines"]
            assert ":" in lines_str
            start, end = map(int, lines_str.split(":"))
            assert start > 0
            assert end > start


def test_build_context_request_always_returns() -> None:
    """Test that build_context_request_for_need_more always returns a dict (never None)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir)
        # Create test files in scope
        (repo_root / "aurion_core").mkdir(parents=True)
        (repo_root / "aurion_core" / "test.py").write_text("# test file\n" * 50)
        
        req_obj = {
            "request_id": "test_012",
            "contract_scope": ["aurion_core/"],
            "contract_forbidden": [],
            # No evidence, no file_refs
        }
        
        # BLOCKER 2: repo_root is required
        ctx_req = build_context_request_for_need_more(req_obj=req_obj, max_files=2, repo_root=repo_root)
        
        assert ctx_req is not None
        assert isinstance(ctx_req, dict)
        assert "files" in ctx_req
        assert "reason" in ctx_req
        # BLOCKER 2: files must be non-empty when scope contains existing files
        assert len(ctx_req["files"]) > 0


def test_build_context_request_requires_repo_root() -> None:
    """Test that build_context_request_for_need_more returns empty files if repo_root is None."""
    req_obj = {
        "request_id": "test_013",
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
    }
    
    # When repo_root is None, function should return context_request with empty files
    # (cannot scan filesystem, but can still return deterministic structure)
    ctx_req = build_context_request_for_need_more(req_obj=req_obj, max_files=2, repo_root=None)
    assert isinstance(ctx_req, dict)
    assert "files" in ctx_req
    assert "reason" in ctx_req
    # Files may be empty when repo_root is None and no file_refs in evidence
    assert isinstance(ctx_req["files"], list)


def test_build_context_request_never_empty_files_when_scope_exists() -> None:
    """Test that context_request.files is never empty when scope contains existing files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir)
        # Create test files in scope
        (repo_root / "aurion_core").mkdir(parents=True)
        (repo_root / "aurion_core" / "test.py").write_text("# test file\n" * 50)
        
        req_obj = {
            "request_id": "test_014",
            "contract_scope": ["aurion_core/"],
            "contract_forbidden": [],
            # No evidence, no file_refs - should fallback to scope files
        }
        
        ctx_req = build_context_request_for_need_more(req_obj=req_obj, max_files=2, repo_root=repo_root)
        
        # BLOCKER 2: files must be non-empty when scope contains existing files
        assert len(ctx_req["files"]) > 0
        assert ctx_req["files"][0]["path"] == "aurion_core/test.py"


def test_evidence_needs_context() -> None:
    """Test evidence_needs_context function."""
    # Sparse evidence
    req_obj_sparse = {
        "request_id": "test_008",
        "contract_scope": ["aurion_core/"],
    }
    assert evidence_needs_context(req_obj_sparse) is True
    
    # Rich evidence
    req_obj_rich = {
        "request_id": "test_009",
        "contract_scope": ["aurion_core/"],
        "evidence": {
            "file_refs": ["aurion_core/test.py:10"],
            "snippets": [{"path": "aurion_core/test.py", "text": "code"}],
        },
    }
    assert evidence_needs_context(req_obj_rich) is False


def test_gate_rejects_too_many_files() -> None:
    """Test that gate rejects candidates with too many files."""
    req_obj = {
        "request_id": "test_010",
        "contract_scope": ["aurion_core/"],
        "contract_forbidden": [],
        "evidence": {
            "file_refs": ["aurion_core/test.py:10"],
        },
    }
    
    # Create a patch with >20 files
    writes = [
        {"path": f"aurion_core/file_{i}.py", "content": "x", "encoding": "utf-8"}
        for i in range(21)
    ]
    
    candidates = [
        {
            "patch_bundle": {
                "writes": writes,
                "deletes": [],
            },
        },
    ]
    
    result = gate_candidates_v2(req_obj=req_obj, candidates=candidates)
    
    assert len(result.decisions) == 1
    assert result.decisions[0].decision == "REJECT"
    assert any("too_many_files" in reason for reason in result.decisions[0].reasons)
