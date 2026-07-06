"""aurion.tools.roadmap_seeder

Roadmap seeder loads roadmap items and writes them to backlog.

Goal:
  - Load roadmap JSON file
  - Load roadmap_state.json (SSOT for done items)
  - Select first N items that are not done
  - Write them to queue/backlog/ as work items

Determinism:
  - Iterate items in file order
  - Filenames: roadmap_<id>_<sha256(payload)[:8]>.json
  - Idempotence: if file exists, don't overwrite
  - Done items tracked in roadmap_state.json
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

from aurion.tools.factory_autopilot_cli import _canonical_json_bytes, _sha256_hex


def _read_json(path: Path) -> Dict[str, Any]:
    """Read JSON file deterministically."""
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, obj: Dict[str, Any]) -> None:
    """Write JSON file with canonical formatting (deterministic)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


@dataclass(frozen=True)
class RoadmapSeedResult:
    created: int
    skipped: int
    backlog_files: List[str]


def _load_roadmap_state(work_root: Path) -> Dict[str, Any]:
    """Load roadmap state from SSOT file."""
    state_path = work_root / ".aurion" / "status" / "roadmap_state.json"
    if not state_path.exists():
        return {"done_items": [], "all_items": []}
    return _read_json(state_path)


def _save_roadmap_state(work_root: Path, state: Dict[str, Any]) -> None:
    """Save roadmap state to SSOT file."""
    state_path = work_root / ".aurion" / "status" / "roadmap_state.json"
    _write_json(state_path, state)


def _is_item_done(item_id: str, roadmap_state: Dict[str, Any], queue_root: Path, work_root: Path) -> bool:
    """Check if roadmap item is done (SSOT: done marker file is primary source).
    
    ROI TASK 1: Done markers are SSOT, checked first.
    PART 3.2: Also check failed markers (blocked items).
    """
    # PART 3.2: Check failed marker (blocked from re-seeding)
    failed_marker = work_root / ".aurion" / "status" / "failed" / f"{item_id}.json"
    if failed_marker.exists():
        return True  # Treat failed as "done" for seeding purposes
    
    # ROI TASK 1: Check explicit done marker file first (SSOT)
    done_marker = work_root / ".aurion" / "status" / "done" / f"{item_id}.json"
    if done_marker.exists():
        return True
    
    # Fallback: check roadmap_state.done_items
    done_items = set(roadmap_state.get("done_items", []))
    if item_id in done_items:
        return True
    
    # Also check queue/done for items with this ID
    done_dir = queue_root / "done"
    if done_dir.exists():
        for item_file in sorted(done_dir.iterdir(), key=lambda p: p.name):
            if item_file.is_file() and item_file.name.endswith(".json"):
                try:
                    item = _read_json(item_file)
                    item_id_in_file = item.get("id") or item.get("impulse_id")
                    if item_id_in_file == item_id:
                        return True
                except (OSError, json.JSONDecodeError, KeyError):
                    continue
    
    return False


def _mark_item_done(item_id: str, work_root: Path, roadmap_state: Dict[str, Any]) -> None:
    """Mark roadmap item as done in state."""
    done_items = set(roadmap_state.get("done_items", []))
    done_items.add(item_id)
    roadmap_state["done_items"] = sorted(list(done_items))
    _save_roadmap_state(work_root, roadmap_state)


def seed_roadmap_items(
    *,
    repo_root: Path,
    work_root: Path,
    queue_root: Path,
    roadmap_path: Path | None = None,
    max_items: int = 5,
) -> Dict[str, Any]:
    """Seed roadmap items into backlog.
    
    Args:
        repo_root: Repository root path
        work_root: Work root path
        queue_root: Queue root (contains backlog/)
        roadmap_path: Path to roadmap JSON (default: repo_root/roadmaps/roadmap_v3.json)
        max_items: Maximum number of items to seed
    
    Returns:
        Dict with created, skipped, backlog_files
    """
    if roadmap_path is None:
        roadmap_path = repo_root / "roadmaps" / "roadmap_v3.json"
    
    if not roadmap_path.exists():
        return {"created": 0, "skipped": 0, "backlog_files": [], "error": "roadmap file not found"}
    
    # Load roadmap
    roadmap = _read_json(roadmap_path)
    if not isinstance(roadmap, dict):
        return {"created": 0, "skipped": 0, "backlog_files": [], "error": "invalid roadmap format"}
    
    items = roadmap.get("items", [])
    if not isinstance(items, list):
        return {"created": 0, "skipped": 0, "backlog_files": [], "error": "roadmap.items must be list"}
    
    # Load roadmap state
    roadmap_state = _load_roadmap_state(work_root)
    roadmap_state["all_items"] = [item.get("id") for item in items if isinstance(item, dict) and item.get("id")]
    
    # Ensure backlog directory exists
    backlog_dir = queue_root / "backlog"
    backlog_dir.mkdir(parents=True, exist_ok=True)
    
    created = 0
    skipped = 0
    backlog_files: List[str] = []
    
    # ROI TASK 3: Group items by bucket and sort by priority
    items_by_bucket: Dict[str, List[Dict[str, Any]]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        bucket = item.get("bucket", "ops")  # Default bucket
        if bucket not in items_by_bucket:
            items_by_bucket[bucket] = []
        items_by_bucket[bucket].append(item)
    
    # Sort items within each bucket by priority (descending, then by id for determinism)
    for bucket in items_by_bucket:
        items_by_bucket[bucket].sort(
            key=lambda x: (-int(x.get("priority", 3)), x.get("id", "")),
        )
    
    # ROI TASK 3: Seed deterministically with bucket balancing (max 2 per bucket per cycle)
    max_per_bucket = 2
    bucket_counts: Dict[str, int] = {}
    
    # Iterate items by bucket, then by priority (deterministic)
    for bucket in sorted(items_by_bucket.keys()):
        bucket_counts[bucket] = 0
        for item in items_by_bucket[bucket]:
            if created >= max_items:
                break
            
            if not isinstance(item, dict):
                skipped += 1
                continue
            
            item_id = item.get("id")
            if not isinstance(item_id, str) or not item_id.strip():
                skipped += 1
                continue
            
            # ROI TASK 3: Check bucket limit
            item_bucket = item.get("bucket", "ops")
            if bucket_counts.get(item_bucket, 0) >= max_per_bucket:
                skipped += 1
                continue
            
            # PART 3.2: Check if item has failed marker (blocked from re-seeding)
            failed_marker = work_root / ".aurion" / "status" / "failed" / f"{item_id}.json"
            if failed_marker.exists():
                skipped += 1
                continue
            
            # Check if item is done
            if _is_item_done(item_id, roadmap_state, queue_root, work_root):
                skipped += 1
                continue
            
            # Check depends_on: all dependencies must be done
            depends_on = item.get("depends_on", [])
            if isinstance(depends_on, list) and len(depends_on) > 0:
                all_deps_done = True
                for dep_id in depends_on:
                    if not isinstance(dep_id, str):
                        all_deps_done = False
                        break
                    if not _is_item_done(dep_id, roadmap_state, queue_root, work_root):
                        all_deps_done = False
                        break
                if not all_deps_done:
                    skipped += 1
                    continue
            
            # Validate item has required fields
            if not item.get("goal"):
                skipped += 1
                continue
            
            if not item.get("success_criteria") or len(item.get("success_criteria", [])) == 0:
                skipped += 1
                continue
            
            # PART 2.2: Normalize item (MED → MEDIUM, HIGH risk constraints)
            item_out = dict(item)  # Create local copy
            
            # Normalize risk_level: MED → MEDIUM
            risk_level = item_out.get("risk_level")
            if isinstance(risk_level, str) and risk_level.strip().upper() == "MED":
                item_out["risk_level"] = "MEDIUM"
            
            # Normalize HIGH risk: ensure constraints.no_nondeterminism=True
            if isinstance(risk_level, str) and risk_level.strip().upper() == "HIGH":
                constraints = item_out.get("constraints")
                if not isinstance(constraints, dict):
                    constraints = {}
                    item_out["constraints"] = constraints
                # Set no_nondeterminism=True if missing or False
                if not constraints.get("no_nondeterminism"):
                    constraints["no_nondeterminism"] = True
            
            # Generate deterministic filename (from normalized item)
            item_hash = _sha256_hex(_canonical_json_bytes(item_out))
            fname = f"roadmap_{item_id}_{item_hash[:8]}.json"
            out_path = backlog_dir / fname
            
            # Idempotence: skip if already exists
            if out_path.exists():
                skipped += 1
                continue
            
            # Write normalized work item to backlog
            _write_json(out_path, item_out)
            created += 1
            backlog_files.append(out_path.relative_to(queue_root).as_posix())
            bucket_counts[item_bucket] = bucket_counts.get(item_bucket, 0) + 1
            
            if created >= max_items:
                break
    
    # Save updated roadmap state
    _save_roadmap_state(work_root, roadmap_state)
    
    return {
        "created": created,
        "skipped": skipped,
        "backlog_files": backlog_files,
    }
