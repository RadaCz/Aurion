"""
AURION RUNTIME PROOF v1.0 - Mandatory Proof System

Every cycle MUST create work/runs/<RUN_ID>/proof.json
If proof is missing or invalid → HARD FAIL
"""
import json
import hashlib
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List

logger = logging.getLogger(__name__)

PROOF_SCHEMA_VERSION = "1.0"


def create_proof(
    run_id: str,
    run_dir: Path,
    goal_source: str,
    goal_id: Optional[str],
    goal_text: str,
    mode: str,
    diff_summary: Optional[Dict[str, Any]] = None,
    git_diff_hash: Optional[str] = None,
    file_hash_list: Optional[List[str]] = None,
    test_results_summary: Optional[Dict[str, Any]] = None,
    exit_code: int = 0,
    failure_reason: Optional[str] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    duration_seconds: Optional[float] = None,
    rollback_performed: bool = False,
    snapshot_id: Optional[str] = None,
    traceback_path: Optional[str] = None,
    versions: Optional[Dict[str, str]] = None,
    core_lock_override_token: Optional[str] = None
) -> Path:
    """
    Create mandatory proof.json for a cycle
    
    Args:
        run_id: RUN_ID
        run_dir: Run directory (work/runs/<RUN_ID>/)
        goal_source: Source of goal (contract, meta, backlog, none)
        goal_id: Goal ID
        goal_text: Goal text
        mode: Run mode (dry-run, normal, soak, ci)
        diff_summary: Summary of file changes {files: [], lines_added: int, lines_removed: int}
        git_diff_hash: Hash of git diff
        file_hash_list: List of file hashes
        test_results_summary: Test results {passed: int, failed: int, total: int}
        exit_code: Exit code (0=PASS, 1=FAIL_SAFE, 2=INCONCLUSIVE, 3=HARD_FAIL)
        failure_reason: Reason for failure (if any)
        start_time: Start time (ISO format)
        end_time: End time (ISO format)
        duration_seconds: Duration in seconds
    
    Returns:
        Path to proof.json
    """
    if not start_time:
        start_time = datetime.now().isoformat() + "Z"
    if not end_time:
        end_time = datetime.now().isoformat() + "Z"
    if duration_seconds is None:
        start_dt = datetime.fromisoformat(start_time.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(end_time.replace("Z", "+00:00"))
        duration_seconds = (end_dt - start_dt).total_seconds()
    
    # Compute change summary from diff_summary
    change_summary = {
        "files_changed": len(diff_summary.get("files", [])) if diff_summary else 0,
        "lines_added": diff_summary.get("lines_added", 0) if diff_summary else 0,
        "lines_removed": diff_summary.get("lines_removed", 0) if diff_summary else 0
    }
    
    proof = {
        "proof_schema_version": PROOF_SCHEMA_VERSION,
        "run_id": run_id,
        "start_time": start_time,
        "end_time": end_time,
        "duration_seconds": duration_seconds,
        "goal_source": goal_source,
        "goal_id": goal_id,
        "goal_text": goal_text,
        "mode": mode,
        "change_summary": change_summary,
        "diff_summary": diff_summary or {"files": [], "lines_added": 0, "lines_removed": 0},
        "git_diff_hash": git_diff_hash,
        "file_hash_list": file_hash_list or [],
        "test_results_summary": test_results_summary or {"passed": 0, "failed": 0, "total": 0},
        "exit_code": exit_code,
        "failure_reason": failure_reason,
        "rollback_performed": rollback_performed,
        "snapshot_id": snapshot_id,
        "traceback_path": traceback_path,
        "versions": versions or {},
        "core_lock_override_token": core_lock_override_token
    }
    
    # Ensure run_dir exists
    run_dir.mkdir(parents=True, exist_ok=True)
    
    proof_path = run_dir / "proof.json"
    try:
        with open(proof_path, 'w', encoding='utf-8') as f:
            json.dump(proof, f, indent=2, ensure_ascii=False)
            f.flush()  # Ensure data is written to disk
            os.fsync(f.fileno())  # Force write to disk (if available)
        
        # Verify file was created
        if not proof_path.exists():
            raise RuntimeError(f"Proof file was not created: {proof_path}")
        
        logger.info(f"[PROOF] Created proof: {proof_path} (size: {proof_path.stat().st_size} bytes)")
        return proof_path
    except Exception as e:
        logger.error(f"[PROOF] Failed to create proof: {e}")
        raise


def verify_runtime_proof(run_dir: Path) -> tuple[bool, Optional[str]]:
    """
    Verify that proof.json exists and is valid
    
    Args:
        run_dir: Run directory (work/runs/<RUN_ID>/)
    
    Returns:
        (is_valid, error_message)
    """
    proof_path = run_dir / "proof.json"
    
    if not proof_path.exists():
        return False, f"Proof missing: {proof_path}"
    
    try:
        with open(proof_path, 'r', encoding='utf-8') as f:
            proof = json.load(f)
        
        # Check required fields
        required_fields = [
            "proof_schema_version",
            "run_id",
            "start_time",
            "end_time",
            "goal_source",
            "goal_text",
            "mode",
            "exit_code"
        ]
        
        for field in required_fields:
            if field not in proof:
                return False, f"Proof missing required field: {field}"
        
        # Check schema version
        if proof.get("proof_schema_version") != PROOF_SCHEMA_VERSION:
            return False, f"Proof schema version mismatch: expected {PROOF_SCHEMA_VERSION}, got {proof.get('proof_schema_version')}"
        
        # Check exit code is valid
        exit_code = proof.get("exit_code")
        if exit_code not in [0, 1, 2, 3]:
            return False, f"Invalid exit code: {exit_code}"
        
        # If exit_code != 0, failure_reason should be present
        if exit_code != 0 and not proof.get("failure_reason"):
            return False, f"Exit code {exit_code} but no failure_reason provided"
        
        return True, None
    
    except json.JSONDecodeError as e:
        return False, f"Proof JSON invalid: {e}"
    except Exception as e:
        return False, f"Proof verification error: {e}"


def compute_diff_summary(target_repo: Path) -> Dict[str, Any]:
    """
    Compute diff summary from target repo
    
    Args:
        target_repo: Target repository path
    
    Returns:
        Dict with files, lines_added, lines_removed
    """
    from aurion.utils.git_ops import is_git_repo
    import subprocess
    
    summary = {
        "files": [],
        "lines_added": 0,
        "lines_removed": 0
    }
    
    if not is_git_repo(target_repo):
        return summary
    
    try:
        # Get git diff --stat
        result = subprocess.run(
            ["git", "diff", "--stat", "HEAD"],
            cwd=str(target_repo),
            capture_output=True,
            text=True,
            timeout=30,
            shell=False
        )
        
        if result.returncode == 0:
            # Parse git diff --stat output
            lines = result.stdout.strip().split('\n')
            for line in lines:
                if '|' in line and 'file' not in line.lower():
                    # Format: "file.py | 10 +5 -3"
                    parts = line.split('|')
                    if len(parts) == 2:
                        filename = parts[0].strip()
                        stats = parts[1].strip()
                        summary["files"].append(filename)
                        
                        # Parse stats (e.g., "10 +5 -3")
                        if '+' in stats:
                            try:
                                added = int(stats.split('+')[1].split()[0])
                                summary["lines_added"] += added
                            except:
                                pass
                        if '-' in stats:
                            try:
                                removed = int(stats.split('-')[1].split()[0])
                                summary["lines_removed"] += removed
                            except:
                                pass
    except Exception as e:
        logger.warning(f"[PROOF] Failed to compute diff summary: {e}")
    
    return summary


def compute_git_diff_hash(target_repo: Path) -> Optional[str]:
    """
    Compute hash of git diff
    
    Args:
        target_repo: Target repository path
    
    Returns:
        Hash of git diff or None
    """
    from aurion.utils.git_ops import is_git_repo
    import subprocess
    
    if not is_git_repo(target_repo):
        return None
    
    try:
        result = subprocess.run(
            ["git", "diff", "HEAD"],
            cwd=str(target_repo),
            capture_output=True,
            text=True,
            timeout=30,
            shell=False
        )
        
        if result.returncode == 0:
            diff_content = result.stdout
            return hashlib.sha256(diff_content.encode()).hexdigest()
    except Exception as e:
        logger.warning(f"[PROOF] Failed to compute git diff hash: {e}")
    
    return None

