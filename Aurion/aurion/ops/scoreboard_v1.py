"""Scoreboard SSOT - positive source of truth for YES metrics (YES SOURCE OF TRUTH V1)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


def _read_json(path: Path, default: Any = None) -> Any:
    """Read JSON file deterministically."""
    if not path.exists():
        return default if default is not None else {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError, TypeError):
        return default if default is not None else {}


def _count_files(directory: Path, pattern: str = "*") -> int:
    """Count files in directory deterministically."""
    if not directory.exists() or not directory.is_dir():
        return 0
    return len(list(sorted(directory.glob(pattern))))


def _count_audit_events(audit_path: Path, event_code: str) -> int:
    """Count audit events with specific code (deterministic)."""
    if not audit_path.exists():
        return 0
    count = 0
    try:
        with open(audit_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                    if isinstance(event, dict) and event.get("code") == event_code:
                        count += 1
                except (json.JSONDecodeError, ValueError, TypeError):
                    continue
    except (OSError, UnicodeDecodeError):
        pass
    return count


def _sum_timeout_counts(timeouts_dir: Path) -> int:
    """Sum timeout counts from timeout marker files (deterministic)."""
    if not timeouts_dir.exists() or not timeouts_dir.is_dir():
        return 0
    total = 0
    for timeout_file in sorted(timeouts_dir.glob("*.json")):
        try:
            timeout_data = _read_json(timeout_file, {})
            if isinstance(timeout_data, dict):
                count = int(timeout_data.get("timeouts", 0) or 0)
                total += count
        except (ValueError, TypeError):
            continue
    return total


def _count_processed_responses(inbox_dir: Path) -> int:
    """Count processed responses (deterministic suffix matching)."""
    if not inbox_dir.exists() or not inbox_dir.is_dir():
        return 0
    processed_suffixes = [
        ".ingested",
        ".processed_zero",
        ".oracle_invalid_empty_patch",
        ".oracle_invalid_empty_patch_after_ctx1",
        ".blocked_need_more",
        ".need_more_waiting",
        ".oracle_timeout_exhausted",
    ]
    count = 0
    # Count files with processed suffixes
    for suffix in processed_suffixes:
        count += _count_files(inbox_dir, f"*{suffix}")
    return count


def compute_scoreboard(
    *,
    repo_root: Path,
    work_root: Path,
    queue_root: Path,
) -> Dict[str, Any]:
    """Compute scoreboard SSOT (deterministic, no time/random).
    
    Returns:
        dict with metrics: cycle, roadmap_done_markers_count, queue_counts,
        oracle metrics, product_artifacts metrics.
    """
    # 1. Supervisor status (from stack_status.json)
    status_candidates = [
        work_root / ".aurion" / "status" / "stack_status.json",
        work_root / "_aurion_work_root" / ".aurion" / "status" / "stack_status.json",
    ]
    status_path = None
    for c in status_candidates:
        if c.exists() and c.is_file():
            status_path = c
            break
    status = _read_json(status_path, {}) if status_path is not None else {}
    cycle = int(status.get("cycle", 0) or 0)
    stop_reason = str(status.get("stop_reason", "") or "")
    created = int(status.get("created", 0) or 0)
    no_progress = int(status.get("no_progress", 0) or 0)
    budgets = status.get("budgets") if isinstance(status.get("budgets"), dict) else {}
    
    # 2. Roadmap done markers
    done_markers_dir = work_root / ".aurion" / "status" / "done"
    done_markers_count = 0
    done_markers_ids: List[str] = []
    if done_markers_dir.exists() and done_markers_dir.is_dir():
        for marker_file in sorted(done_markers_dir.glob("*.json")):
            if marker_file.is_file():
                done_markers_count += 1
                done_markers_ids.append(marker_file.stem)
    done_markers_ids = sorted(done_markers_ids)
    
    # 3. Queue counts
    queue_counts = {
        "backlog": _count_files(queue_root / "backlog"),
        "done": _count_files(queue_root / "done"),
        "failed": _count_files(queue_root / "failed"),
        "no_progress": _count_files(queue_root / "no_progress"),
    }
    
    # 4. Oracle metrics
    oracle_inbox_dir = work_root / ".aurion" / "oracle" / "inbox"
    oracle_inbox_total = _count_files(oracle_inbox_dir)
    oracle_processed_total = _count_processed_responses(oracle_inbox_dir)
    oracle_unprocessed_total = max(0, oracle_inbox_total - oracle_processed_total)
    
    # Timeouts total
    timeouts_dir = work_root / ".aurion" / "oracle" / "timeouts"
    timeouts_total = _sum_timeout_counts(timeouts_dir)
    
    # Cache hits total (from audit log)
    audit_path = work_root / ".aurion" / "oracle" / "audit.jsonl"
    cache_hits_total = _count_audit_events(audit_path, "ORACLE_CACHE_HIT")
    
    # 5. Product artifacts
    studio_out_dir = repo_root / "studio" / "out"
    studio_artifacts_present = (
        (studio_out_dir / "demo").exists() or
        (studio_out_dir / "full").exists() or
        (studio_out_dir / "health.json").exists()
    )
    
    # v246+: game artifact presence is a work_root product surface (not repo_root).
    # Presence requires the index to match the on-disk artifacts.
    game_out_dir = work_root / "game" / "out"
    game_index_path = game_out_dir / "game_index.json"
    artifacts_dir = game_out_dir / "artifacts"

    def _sha256_bytes(data: bytes) -> str:

        h = hashlib.sha256()
        h.update(data)
        return h.hexdigest()

    def _sha256_file(p: Path) -> str:

        h = hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()

    game_index_present = False
    game_artifacts_present = False
    try:
        report_p = work_root / "reports" / "game_artifact_index.json"
        report = _read_json(report_p, {}) if report_p.is_file() else {}
        if (
            isinstance(report, dict)
            and str(report.get("schema") or "") == "game_artifact_index_v1"
            and report.get("ok") is True
            and isinstance(report.get("index_sha256"), str)
        ):
            if game_index_path.is_file():
                idx_bytes = game_index_path.read_bytes()
                # Index file must match the report (byte-identical hash).
                if _sha256_bytes(idx_bytes) == str(report.get("index_sha256") or ""):
                    game_index_present = True

            # Artifacts present requires: index present + artifacts dir present + index items validate.
            items = report.get("items")
            if game_index_present and artifacts_dir.is_dir() and isinstance(items, list):
                ok_items = True
                count_files = 0
                for it in items:
                    if not isinstance(it, dict):
                        ok_items = False
                        break
                    rel = str(it.get("path") or "")
                    sha = str(it.get("sha256") or "")
                    nbytes = it.get("bytes")
                    if not rel or "\\" in rel or rel.startswith("/"):
                        ok_items = False
                        break
                    if not rel.startswith("artifacts/"):
                        ok_items = False
                        break
                    fp = game_out_dir / Path(rel)
                    if not fp.is_file():
                        ok_items = False
                        break
                    if _sha256_file(fp) != sha:
                        ok_items = False
                        break
                    try:
                        if int(nbytes) != int(fp.stat().st_size):
                            ok_items = False
                            break
                    except (OSError, ValueError, TypeError):
                        ok_items = False
                        break
                    count_files += 1
                # Require at least 2 artifact files to count as present.
                if ok_items and count_files >= 2:
                    game_artifacts_present = True
    except (OSError, ValueError, TypeError, RuntimeError):
        game_index_present = False
        game_artifacts_present = False
    
    # Normalize status path so output stays deterministic across different
    # absolute work_root locations (Windows temp dirs, CI workspaces, etc.).
    status_rel = ""
    if status_path is not None:
        try:
            status_rel = str(status_path.relative_to(work_root)).replace("\\", "/")
        except ValueError:
            # If status_path isn't under work_root for any reason, keep only basename.
            status_rel = status_path.name

    # V218: Player-belief + pressure numeric metrics (derived from runtime-only reports).
    belief_path = work_root / "reports" / "player_belief_summary.json"
    belief = _read_json(belief_path, {}) if belief_path.exists() else {}
    threat_level = 0
    raid_events_count = 0
    player_rewards_total = 0
    belief_summary_ok = False
    if isinstance(belief, dict) and str(belief.get("schema") or "") == "player_belief_summary_v1":
        try:
            threat_level = int(belief.get("threat_level") or 0)
        except (OSError, ValueError, TypeError):
            threat_level = 0
        try:
            raid_events_count = int(belief.get("raid_events_count") or 0)
        except (OSError, ValueError, TypeError):
            raid_events_count = 0
        try:
            player_rewards_total = int(belief.get("player_rewards_total") or 0)
        except (OSError, ValueError, TypeError):
            player_rewards_total = 0
        belief_summary_ok = bool(belief.get("ok") is True)
    # Clamp for stable scoreboard.
    if threat_level < 0:
        threat_level = 0
    if threat_level > 100:
        threat_level = 100
    if raid_events_count < 0:
        raid_events_count = 0
    if player_rewards_total < 0:
        player_rewards_total = 0

    scoreboard = {
        "schema": "scoreboard_v1",
        "supervisor_status_path": status_rel,
        "cycle": cycle,
        "stop_reason": stop_reason,
        "created": created,
        "no_progress": no_progress,
        "budgets": budgets,
        "roadmap_done_markers_count": done_markers_count,
        "roadmap_done_markers_ids": done_markers_ids,
        "queue_counts": queue_counts,
        "oracle": {
            "responses_inbox_total": oracle_inbox_total,
            "responses_processed_total": oracle_processed_total,
            "responses_unprocessed_total": oracle_unprocessed_total,
            "timeouts_total": timeouts_total,
            "cache_hits_total": cache_hits_total,
        },
        "product_artifacts": {
            "studio_artifacts_present": studio_artifacts_present,
            "game_artifacts_present": game_artifacts_present,
            "game_index_present": game_index_present,
        },
        # V218: numeric gameplay-facing scoreboard metrics
        "threat_level": int(threat_level),
        "raid_events_count": int(raid_events_count),
        "player_rewards_total": int(player_rewards_total),
        "belief_summary_ok": bool(belief_summary_ok),
    }
    
    return scoreboard


def write_scoreboard(
    *,
    repo_root: Path,
    work_root: Path,
    queue_root: Path,
) -> Path:
    """Write scoreboard to SSOT file (deterministic).
    
    Returns:
        Path to scoreboard.json file
    """
    scoreboard = compute_scoreboard(
        repo_root=repo_root,
        work_root=work_root,
        queue_root=queue_root,
    )
    
    scoreboard_path = work_root / ".aurion" / "status" / "scoreboard.json"
    scoreboard_path.parent.mkdir(parents=True, exist_ok=True)

    # Write with canonical JSON (deterministic)
    scoreboard_json = canonical_dumps(scoreboard)
    scoreboard_path.write_text(scoreboard_json + "\n", encoding="utf-8")

    return scoreboard_path


def load_scoreboard(work_root: Path) -> Dict[str, Any]:
    """Load the persisted scoreboard for a workdir, or {} if none exists yet.

    Reads the SSOT file written by write_scoreboard
    (<work_root>/.aurion/status/scoreboard.json); also accepts the legacy
    <work_root>/ops/scoreboard_v1.json. Never raises — returns {} on absence,
    so consumers (e.g. /api/game/ops/summary) degrade gracefully instead of 500.
    """
    root = Path(work_root)
    for rel in (Path(".aurion") / "status" / "scoreboard.json",
                Path("ops") / "scoreboard_v1.json"):
        data = _read_json(root / rel, default=None)
        if isinstance(data, dict) and data:
            return data
    return {}
