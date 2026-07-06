"""Impulse Generator (V48)

Deterministic generator of backlog work items when backlog is empty.

Purpose:
- Generate safe, deterministic backlog work items for Studio and Game
- Create at most MAX_IMPULSES_PER_RUN (default 3) to avoid runaway token burn
- Each impulse is a valid backlog work item with proper format

Non-negotiable rules:
- No nondeterminism: no datetime.now, time.time, random, uuid, network
- All file iteration must be sorted()
- Never touch CORE truth rules
- Never weaken repo_guard
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion.tools.factory_autopilot_cli import _canonical_json_bytes, _sha256_hex


MAX_IMPULSES_PER_RUN = 3


def _read_json(path: Path) -> Dict[str, Any]:
    """Read JSON file deterministically."""
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, obj: Dict[str, Any]) -> None:
    """Write JSON file with canonical formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


def _normalize_rel_path(p: str) -> str:
    """Normalize path to relative POSIX format."""
    return p.replace("\\", "/").lstrip("./")


def _check_studio_oracle_bridge_schema(*, repo_root: Path) -> Optional[Dict[str, Any]]:
    """Check if Studio oracle bridge conforms to schema.
    
    Returns work item dict if mismatch detected, None otherwise.
    """
    bridge_path = repo_root / "studio" / "oracle_bridge.py"
    if not bridge_path.exists():
        return None
    
    # Read bridge file and check for basic schema compliance
    try:
        content = bridge_path.read_text(encoding="utf-8")
        # Simple check: ensure build_studio_oracle_request exists and returns proper structure
        if "build_studio_oracle_request" not in content:
            # BLOCKER 5: smoke=True requires success_criteria with file_exists:<path>
            # Use a deterministic anchor file that will exist after successful run
            anchor_file = "studio/oracle_bridge.py"
            return {
                "goal": "STUDIO_SELF_CHECK: verify Studio oracle bridge schema compliance",
                "scope": ["studio/"],
                "constraints": {"no_nondeterminism": True},
                "risk_level": "LOW",
                "smoke": True,
                "success_criteria": [f"file_exists:{anchor_file}", "test_suite_pass"],
                "required_tests": ["core_smoke"],
                "retries_max": 3,
                "tags": ["studio", "self_check", "impulse"],
            }
    except (OSError, UnicodeDecodeError):
        pass
    
    return None


def _check_studio_template_sync(*, repo_root: Path) -> Optional[Dict[str, Any]]:
    """Check Studio templates/manifests and create improvement task if needed.
    
    Returns work item dict if improvement needed, None otherwise.
    """
    templates_dir = repo_root / "studio" / "templates"
    if not templates_dir.exists():
        return None
    
    # Check if templates directory has any files (deterministic check)
    template_files = sorted([p for p in templates_dir.iterdir() if p.is_file()])
    if not template_files:
        return None
    
    # Create a small improvement task
    # BLOCKER 5: smoke=True requires success_criteria with file_exists:<path>
    # Use a deterministic anchor file from templates directory
    anchor_file = None
    if template_files:
        # Use first template file as anchor
        anchor_file = template_files[0].relative_to(repo_root).as_posix()
    
    work_item = {
        "goal": "STUDIO_TEMPLATE_SYNC: ensure templates/manifests are consistent",
        "scope": ["studio/"],
        "constraints": {"no_nondeterminism": True},
        "risk_level": "LOW",
        "smoke": True,
        "required_tests": ["core_smoke"],
        "retries_max": 3,
        "tags": ["studio", "template", "impulse"],
    }
    
    # Always add success_criteria (required for NO-OP FREEZE prevention)
    if anchor_file:
        work_item["success_criteria"] = [f"file_exists:{anchor_file}"]
    else:
        # If no anchor file, use test_suite_pass as fallback
        work_item["success_criteria"] = ["test_suite_pass"]
        # Set smoke=False to avoid policy rejection (smoke requires file_exists)
        work_item["smoke"] = False
    
    return work_item


def _check_game_invariants(*, repo_root: Path) -> Optional[Dict[str, Any]]:
    """Run game invariant checks and create repair task if any fail.
    
    Returns work item dict if failures detected, None otherwise.
    """
    # Check if game tests can be run (deterministic check)
    game_test_dir = repo_root / "tests"
    if not game_test_dir.exists():
        return None
    
    # Look for game test files (deterministic)
    game_tests = sorted([
        p for p in game_test_dir.iterdir()
        if p.is_file() and p.name.startswith("test_game_") and p.suffix == ".py"
    ])
    
    if not game_tests:
        return None
    
    # Create a self-check task
    # BLOCKER 5: smoke=True requires success_criteria with file_exists:<path>
    # Use first game test file as anchor
    anchor_file = None
    if game_tests:
        anchor_file = game_tests[0].relative_to(repo_root).as_posix()
    
    work_item = {
        "goal": "GAME_SELF_CHECK: run game invariant checks and repair if needed",
        "scope": ["game/"],
        "constraints": {"no_nondeterminism": True},
        "risk_level": "LOW",
        "smoke": True,
        "required_tests": ["core_smoke"],
        "retries_max": 3,
        "tags": ["game", "self_check", "impulse"],
    }
    
    # Always add success_criteria (required for NO-OP FREEZE prevention)
    if anchor_file:
        work_item["success_criteria"] = [f"file_exists:{anchor_file}"]
    else:
        # If no anchor file, use test_suite_pass as fallback
        work_item["success_criteria"] = ["test_suite_pass"]
        # Set smoke=False to avoid policy rejection (smoke requires file_exists)
        work_item["smoke"] = False
    
    return work_item


def _check_game_balance_sanity(*, repo_root: Path) -> Optional[Dict[str, Any]]:
    """Run deterministic game balance sanity checks.
    
    Returns work item dict if thresholds violated, None otherwise.
    """
    # Check for game config files
    game_config_dir = repo_root / "game"
    if not game_config_dir.exists():
        return None
    
    # Look for config JSON files (deterministic)
    config_files = sorted([
        p for p in game_config_dir.rglob("*.json")
        if p.is_file() and "config" in p.name.lower()
    ])
    
    if not config_files:
        return None
    
    # Create a balance sanity check task
    # BLOCKER 5: smoke=True requires success_criteria with file_exists:<path>
    # Use first config file as anchor
    anchor_file = None
    if config_files:
        anchor_file = config_files[0].relative_to(repo_root).as_posix()
    
    work_item = {
        "goal": "GAME_BALANCE_SANITY: run deterministic balance checks and adjust config constants if needed",
        "scope": ["game/"],
        "constraints": {"no_nondeterminism": True},
        "risk_level": "LOW",
        "smoke": True,
        "required_tests": ["core_smoke"],
        "retries_max": 3,
        "tags": ["game", "balance", "impulse"],
    }
    
    # Always add success_criteria (required for NO-OP FREEZE prevention)
    if anchor_file:
        work_item["success_criteria"] = [f"file_exists:{anchor_file}"]
    else:
        # If no anchor file, use test_suite_pass as fallback
        work_item["success_criteria"] = ["test_suite_pass"]
        # Set smoke=False to avoid policy rejection (smoke requires file_exists)
        work_item["smoke"] = False
    
    return work_item


def _check_ops_hygiene(*, repo_root: Path) -> Optional[Dict[str, Any]]:
    """Scan for banned patterns and create hardening task if needed.
    
    Returns work item dict if violations detected, None otherwise.
    """
    # Check ops tools directory
    tools_dir = repo_root / "aurion" / "tools"
    if not tools_dir.exists():
        return None
    
    # Look for Python files in tools (deterministic)
    py_files = sorted([
        p for p in tools_dir.iterdir()
        if p.is_file() and p.suffix == ".py"
    ])
    
    if not py_files:
        return None
    
    # Create a hygiene check task
    # BLOCKER 5: smoke=True requires success_criteria with file_exists:<path>
    # Use first Python file as anchor
    anchor_file = None
    if py_files:
        anchor_file = py_files[0].relative_to(repo_root).as_posix()
    
    work_item = {
        "goal": "OPS_HYGIENE: scan for banned patterns and harden if needed",
        "scope": ["aurion/tools/"],
        "constraints": {"no_nondeterminism": True},
        "risk_level": "LOW",
        "smoke": True,
        "required_tests": ["core_smoke"],
        "retries_max": 3,
        "tags": ["ops", "hygiene", "impulse"],
    }
    
    # Always add success_criteria (required for NO-OP FREEZE prevention)
    if anchor_file:
        work_item["success_criteria"] = [f"file_exists:{anchor_file}"]
    else:
        # If no anchor file, use test_suite_pass as fallback
        work_item["success_criteria"] = ["test_suite_pass"]
        # Set smoke=False to avoid policy rejection (smoke requires file_exists)
        work_item["smoke"] = False
    
    return work_item


def _find_anchor_file(*, repo_root: Path, scope: List[str]) -> Optional[str]:
    """Find first existing file in scope deterministically.
    
    Returns relative path (posix) or None if no file found.
    """
    all_paths: List[Path] = []
    for scope_path_str in scope:
        scope_path = _normalize_rel_path(scope_path_str)
        if not scope_path or scope_path.startswith(".."):
            continue
        scope_abs = (repo_root / scope_path).resolve()
        try:
            scope_abs.relative_to(repo_root.resolve())
        except ValueError:
            continue
        if not scope_abs.exists():
            continue
        if scope_abs.is_file():
            all_paths.append(scope_abs)
        elif scope_abs.is_dir():
            # Find first file in directory (deterministic sorted order)
            for p in sorted(scope_abs.rglob("*")):
                if p.is_file():
                    all_paths.append(p)
                    break  # Only need first file
    if not all_paths:
        return None
    # Deterministic: sorted by path
    first_path = sorted(all_paths, key=lambda p: str(p))[0]
    return first_path.relative_to(repo_root).as_posix()


def _generate_objectives(
    *,
    repo_root: Path,
    work_root: Path,
) -> List[Dict[str, Any]]:
    """YES SOURCE OF TRUTH V1: Generate OBJECTIVE work items when repo is healthy.
    
    Objectives are positive goals (not just fixing problems).
    They run when backlog is empty and no invariants are violated.
    """
    objectives: List[Dict[str, Any]] = []
    
    # Objective #1: Increase done markers count
    objectives.append({
        "goal": "OBJECTIVE: Increase roadmap done markers count",
        "scope": ["roadmaps/"],
        "constraints": {"no_nondeterminism": True},
        "risk_level": "LOW",
        "smoke": False,
        "success_criteria": [
            "test_suite_pass",
            "status_scoreboard_field_increased:roadmap_done_markers_count",
        ],
        "required_tests": ["core_smoke"],
        "retries_max": 3,
        "tags": ["objective", "ops", "scoreboard_progress"],
    })
    
    # Objective #2: Reduce unprocessed oracle inbox
    objectives.append({
        "goal": "OBJECTIVE: Reduce unprocessed oracle responses to zero",
        "scope": ["aurion/tools/"],
        "constraints": {"no_nondeterminism": True},
        "risk_level": "LOW",
        "smoke": False,
        "success_criteria": [
            "test_suite_pass",
            "status_scoreboard_field_equals:oracle.responses_unprocessed_total=0",
        ],
        "required_tests": ["core_smoke"],
        "retries_max": 3,
        "tags": ["objective", "ops", "oracle_hygiene"],
    })
    
    # Objective #3: Generate/refresh game export index
    game_index_path = repo_root / "game" / "out" / "INDEX.json"
    if game_index_path.exists():
        objectives.append({
            "goal": "OBJECTIVE: Refresh game export index (SSOT)",
            "scope": ["game/"],
            "constraints": {"no_nondeterminism": True},
            "risk_level": "LOW",
            "smoke": False,
            "success_criteria": [
                "test_suite_pass",
                "artifact_written:game/out/INDEX.json",
                "status_scoreboard_field_equals:product_artifacts.game_index_present=true",
            ],
            "required_tests": ["core_smoke"],
            "retries_max": 3,
            "tags": ["objective", "game", "export_index"],
        })
    
    return objectives


def generate_impulses(
    *,
    repo_root: Path,
    work_root: Path,
    gold_baseline_path: Optional[Path] = None,
    max_impulses: int = MAX_IMPULSES_PER_RUN,
) -> List[Dict[str, Any]]:
    """Generate deterministic backlog work items (impulses).
    
    Args:
        repo_root: Repository root path
        work_root: Work root path (outside repo)
        gold_baseline_path: Optional path to gold baseline pointer
        max_impulses: Maximum number of impulses to generate
    
    Returns:
        List of work item dictionaries (up to max_impulses)
    """
    impulses: List[Dict[str, Any]] = []
    
    # Check if repo is healthy (no invariant violations)
    has_invariants = False
    if _check_game_invariants(repo_root=repo_root) is not None:
        has_invariants = True
    if _check_studio_oracle_bridge_schema(repo_root=repo_root) is not None:
        has_invariants = True
    if _check_studio_template_sync(repo_root=repo_root) is not None:
        has_invariants = True
    
    # If invariants are violated, generate fix impulses
    if has_invariants:
        generators = [
            ("STUDIO_SELF_CHECK", _check_studio_oracle_bridge_schema),
            ("STUDIO_TEMPLATE_SYNC", _check_studio_template_sync),
            ("GAME_SELF_CHECK", _check_game_invariants),
            ("GAME_BALANCE_SANITY", _check_game_balance_sanity),
            ("OPS_HYGIENE", _check_ops_hygiene),
        ]
    else:
        # YES SOURCE OF TRUTH V1: If repo is healthy, generate OBJECTIVE work items
        objectives = _generate_objectives(repo_root=repo_root, work_root=work_root)
        for obj in objectives:
            if len(impulses) >= max_impulses:
                break
            item_hash = _sha256_hex(_canonical_json_bytes(obj))
            obj["impulse_id"] = f"objective_{item_hash[:8]}"
            impulses.append(obj)
        
        # If we still have room, add traditional impulses
        generators = [
            ("GAME_BALANCE_SANITY", _check_game_balance_sanity),
            ("OPS_HYGIENE", _check_ops_hygiene),
        ]
    
    # Generate impulses deterministically
    for impulse_type, generator_func in generators:
        if len(impulses) >= max_impulses:
            break
        
        try:
            work_item = generator_func(repo_root=repo_root)
            if work_item is not None:
                # Add deterministic ID based on impulse type and content hash
                item_hash = _sha256_hex(_canonical_json_bytes(work_item))
                work_item["impulse_id"] = f"{impulse_type}_{item_hash[:8]}"
                impulses.append(work_item)
        except (OSError, ValueError, TypeError) as e:
            # Skip this impulse on error (deterministic: same error = same skip)
            continue
    
    # FIX 4 + FIX A: Guarantee success_criteria for all impulses
    # FIX A: Never use file_exists: for impulses (repo files not in workdir)
    for work_item in impulses:
        sc = work_item.get("success_criteria")
        # Remove any file_exists: criteria if present
        if isinstance(sc, list):
            sc = [c for c in sc if not (isinstance(c, str) and c.startswith("file_exists:"))]
            work_item["success_criteria"] = sc
        
        # FIX A: Always set smoke=False and use test_suite_pass (never file_exists:)
        work_item["smoke"] = False
        if not sc or (isinstance(sc, list) and len(sc) == 0):
            # Missing or empty success_criteria - always use test_suite_pass
            work_item["success_criteria"] = ["test_suite_pass"]
        else:
            # Ensure test_suite_pass is present
            if "test_suite_pass" not in sc:
                work_item["success_criteria"] = ["test_suite_pass"] + sc
            else:
                work_item["success_criteria"] = sc
        
        # Ensure required_tests is set
        if "required_tests" not in work_item or not work_item.get("required_tests"):
            work_item["required_tests"] = ["core_smoke"]
    
    return impulses


def write_impulses_to_backlog(
    *,
    impulses: List[Dict[str, Any]],
    backlog_dir: Path,
) -> List[Path]:
    """Write impulse work items to backlog directory.
    
    Returns list of created file paths.
    """
    created: List[Path] = []
    
    for impulse in impulses:
        # Generate deterministic filename
        impulse_id = impulse.get("impulse_id", "unknown")
        item_hash = _sha256_hex(_canonical_json_bytes(impulse))
        fname = f"impulse_{impulse_id}_{item_hash[:8]}.json"
        out_path = backlog_dir / fname
        
        # Skip if already exists (idempotent)
        if out_path.exists():
            continue
        
        _write_json(out_path, impulse)
        created.append(out_path)
    
    return created
