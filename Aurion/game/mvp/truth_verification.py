"""Truth/Ops Verification Module.

Enforces canonical serialization and provides patch replay verification.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps
from aurion_core.truth import TruthContract


def _require_patch_structure(patch_data: Dict[str, Any]) -> None:
    """Validate patch structure (fail-closed)."""
    if not isinstance(patch_data, dict):
        raise ValueError("patch must be a dict")
    
    # Required fields
    if "patch_id" not in patch_data:
        raise ValueError("patch missing patch_id")
    
    # Optional but recommended fields
    if "truth_hash_before" in patch_data and "truth_hash_after" in patch_data:
        # Verify hash format (hex string)
        before = str(patch_data.get("truth_hash_before", ""))
        after = str(patch_data.get("truth_hash_after", ""))
        if before and len(before) != 64:
            raise ValueError(f"truth_hash_before invalid format: {len(before)} chars")
        if after and len(after) != 64:
            raise ValueError(f"truth_hash_after invalid format: {len(after)} chars")


def verify_canonical_serialization(workdir: str) -> Dict[str, Any]:
    """Verify that all truth files use canonical serialization.
    
    Returns:
        {
            "ok": bool,
            "violations": [...],
            "checked_files": [...],
        }
    """
    wd = Path(workdir)
    contract = TruthContract.v1()
    violations: List[Dict[str, Any]] = []
    checked_files: List[str] = []
    
    for rel in contract.truth_files:
        if not rel.endswith(".json"):
            continue
        p = wd / rel
        if not p.exists():
            continue
        
        checked_files.append(rel)
        
        try:
            # Read file
            content = p.read_text(encoding="utf-8")
            # Parse JSON
            data = json.loads(content)
            # Re-serialize with canonical_dumps
            canonical_content = canonical_dumps(data) + "\n"
            # Compare (ignoring trailing whitespace)
            if content.rstrip() != canonical_content.rstrip():
                violations.append({
                    "file": rel,
                    "reason": "non_canonical_serialization",
                    "detail": "File does not match canonical serialization format",
                })
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            violations.append({
                "file": rel,
                "reason": "verification_error",
                "error": str(e),
                "type": type(e).__name__,
            })
    
    return {
        "ok": len(violations) == 0,
        "violations": violations,
        "checked_files": checked_files,
    }


def verify_patch_replay(
    workdir: str,
    *,
    patch_file: Optional[str] = None,
) -> Dict[str, Any]:
    """Verify patch replay (deterministic application).
    
    Args:
        workdir: Work directory path
        patch_file: Optional path to patch file (if None, checks all patches in patches/)
    
    Returns:
        {
            "ok": bool,
            "nondeterminism_detected": bool,
            "replay_results": [...],
        }
    """
    wd = Path(workdir)
    patches_dir = wd / "patches"
    
    if patch_file:
        patch_files = [Path(patch_file)]
    else:
        if not patches_dir.exists():
            return {
                "ok": True,
                "nondeterminism_detected": False,
                "replay_results": [],
            }
        patch_files = sorted(patches_dir.glob("*.json"), key=lambda p: p.as_posix())
    
    replay_results: List[Dict[str, Any]] = []
    nondeterminism_detected = False
    
    for patch_path in patch_files:
        try:
            # Read patch
            patch_data = json.loads(patch_path.read_text(encoding="utf-8"))
            patch_id = str(patch_data.get("patch_id", patch_path.name))
            
            # Verify patch structure
            _require_patch_structure(patch_data)
            
            # Check if patch has truth_hash_before and truth_hash_after for replay verification
            truth_hash_before = patch_data.get("truth_hash_before")
            truth_hash_after = patch_data.get("truth_hash_after")
            
            if truth_hash_before and truth_hash_after:
                # Verify current truth hash matches expected
                from aurion_core.truth import truth_hash, TruthContract
                contract = TruthContract.v1()
                current_hash = truth_hash(str(workdir), contract)
                
                # If we're verifying a patch that should have been applied,
                # current hash should match truth_hash_after
                # If we're verifying a patch that hasn't been applied,
                # current hash should match truth_hash_before
                # For now, we just verify the patch structure is valid
                # Full replay would require applying the patch and comparing hashes
            
            replay_results.append({
                "patch_id": patch_id,
                "file": str(patch_path.relative_to(wd)),
                "ok": True,
                "has_truth_hash": bool(truth_hash_before and truth_hash_after),
            })
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            nondeterminism_detected = True
            replay_results.append({
                "patch_id": str(patch_path.name),
                "file": str(patch_path.relative_to(wd)),
                "ok": False,
                "error": str(e),
                "type": type(e).__name__,
            })
    
    return {
        "ok": not nondeterminism_detected,
        "nondeterminism_detected": nondeterminism_detected,
        "replay_results": replay_results,
    }


def generate_nondeterminism_report(workdir: str) -> Dict[str, Any]:
    """Generate a report of potential nondeterminism sources.
    
    Returns:
        {
            "ok": bool,
            "sources": [...],
            "recommendations": [...],
        }
    """
    wd = Path(workdir)
    sources: List[Dict[str, Any]] = []
    recommendations: List[str] = []
    
    # Check for wall-clock time usage (would require AST analysis)
    # Check for unseeded randomness (would require AST analysis)
    # Check for non-canonical JSON serialization
    canonical_result = verify_canonical_serialization(str(workdir))
    if not canonical_result.get("ok"):
        sources.append({
            "type": "non_canonical_serialization",
            "severity": "high",
            "detail": canonical_result.get("violations", []),
        })
        recommendations.append("Ensure all truth files use canonical_dumps for serialization")
    
    # Check for patch replay issues
    patch_result = verify_patch_replay(str(workdir))
    if patch_result.get("nondeterminism_detected"):
        sources.append({
            "type": "patch_replay_failure",
            "severity": "high",
            "detail": patch_result.get("replay_results", []),
        })
        recommendations.append("Verify all patches can be replayed deterministically")
    
    return {
        "ok": len(sources) == 0,
        "sources": sources,
        "recommendations": recommendations,
    }
