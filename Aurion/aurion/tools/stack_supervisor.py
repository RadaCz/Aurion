"""aurion.tools.stack_supervisor

Stack supervisor orchestrates Studio, Game ticker, Organism, and Roadmap seeder.

Goal:
  Single command runs entire stack:
    - Studio server (if enabled)
    - Game ticker (if enabled)
    - Organism live loop (if enabled)
    - Roadmap seeder (if enabled)
    - Oracle poller (if enabled separately)

  Supervisor runs in cycles, maintains SSOT status, restarts processes on failure.

Design:
  - Deterministic: all file operations use sorted() iteration
  - No nondeterminism in truth scope (no time/random/uuid)
  - PID locks prevent duplicate subprocesses
  - Status JSON written after each cycle with sort_keys=True

Usage:
  python -m aurion.tools.stack_supervisor --queue-root <path> --enable studio game organism roadmap --mode prod
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Set

from aurion.tools.work_root_resolver import resolve_work_root

# Global dict to keep log file handles alive (prevent garbage collection)
_log_file_handles: Dict[str, Any] = {}


def _read_json(path: Path) -> Dict[str, Any]:
    """Read JSON file deterministically."""
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, obj: Dict[str, Any]) -> None:
    """Write JSON file with canonical formatting (deterministic)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )


def _load_status(status_path: Path) -> Dict[str, Any]:
    """Load stack status from SSOT file."""
    if not status_path.exists():
        return {
            "cycle": 0,
            "counts": {"backlog": 0, "done": 0, "failed": 0, "no_progress": 0},
            "oracle": {
                "calls": 0,
                "errors": 0,
                "timeouts_total": 0,
                "cache_hits_total": 0,
                "timeout_exhausted_total": 0,
            },
            "roadmap": {"done_tasks": 0, "total_tasks": 0},
            "run_ids": [],
            "crash_count": {},
            "last_error": {},
            "stop_reason": None,
            "budget_limits": {
                "max_oracle_calls_total": 0,
                "max_failed_items_per_cycle": 0,
                "max_consecutive_no_progress_cycles": 0,
                "max_oracle_timeouts_total": 0,
                "budget_oracle_calls_per_cycle": 0,
                "oracle_timeout_seconds": 0,
            },
            "budgets": {
                "oracle_calls_total": 0,
                "oracle_calls_this_cycle": 0,
                "failed_items_this_cycle": 0,
                "consecutive_no_progress_cycles": 0,
                "archive_errors": 0,
            },
            "prev_counts": {"backlog": 0, "done": 0, "failed": 0, "no_progress": 0},
            "prev_oracle": {"calls": 0, "errors": 0},
            "progress": {"last_fingerprint": None},
        }
    status = _read_json(status_path)
    # Ensure budget_limits exists (defaults only; do not depend on runtime args here).
    if "budget_limits" not in status:
        status["budget_limits"] = {
            "max_oracle_calls_total": 0,
            "max_failed_items_per_cycle": 0,
            "max_consecutive_no_progress_cycles": 0,
            "max_oracle_timeouts_total": 0,
            "budget_oracle_calls_per_cycle": 0,
            "oracle_timeout_seconds": 0,
        }

    # Ensure budgets exist
    if "budgets" not in status:
        status["budgets"] = {
            "oracle_calls_total": 0,
            "oracle_calls_this_cycle": 0,
            "failed_items_this_cycle": 0,
            "consecutive_no_progress_cycles": 0,
            "archive_errors": 0,
        }
    if "stop_reason" not in status:
        status["stop_reason"] = None
    if "prev_counts" not in status:
        status["prev_counts"] = {"backlog": 0, "done": 0, "failed": 0, "no_progress": 0}
    if "prev_oracle" not in status:
        status["prev_oracle"] = {"calls": 0, "errors": 0}
    if "progress" not in status:
        status["progress"] = {"last_fingerprint": None}
    # ROI 1: Ensure oracle health metrics exist
    if "oracle" not in status:
        status["oracle"] = {
            "calls": 0,
            "errors": 0,
            "timeouts_total": 0,
            "cache_hits_total": 0,
            "timeout_exhausted_total": 0,
        }
    else:
        # Ensure all oracle health fields exist
        oracle = status["oracle"]
        if "timeouts_total" not in oracle:
            oracle["timeouts_total"] = 0
        if "cache_hits_total" not in oracle:
            oracle["cache_hits_total"] = 0
        if "timeout_exhausted_total" not in oracle:
            oracle["timeout_exhausted_total"] = 0
    return status


def _save_status(status_path: Path, status: Dict[str, Any]) -> None:
    """Save stack status to SSOT file (deterministic)."""
    _write_json(status_path, status)


def _pid_alive(pid: int) -> bool:
    """Check if process is alive (Windows-safe, Fix 3)."""
    try:
        if sys.platform == "win32":
            # Windows: use ctypes to check process
            import ctypes
            from ctypes import wintypes
            
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if handle == 0:
                return False
            
            exit_code = wintypes.DWORD()
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                kernel32.CloseHandle(handle)
                return exit_code.value == STILL_ACTIVE
            else:
                kernel32.CloseHandle(handle)
                return False
        else:
            # POSIX: use os.kill
            os.kill(pid, 0)  # Signal 0 doesn't kill, just checks existence
            return True
    except (OSError, ValueError, AttributeError):
        return False


def _check_pid_lock(work_root: Path, process_name: str) -> bool:
    """Check if process is running (Windows-safe, Fix 3)."""
    lock_path = work_root / ".aurion" / "locks" / f"{process_name}.pid"
    if not lock_path.exists():
        return False
    try:
        pid = int(lock_path.read_text(encoding="utf-8").strip())
        # Check if process exists (Windows-safe)
        if _pid_alive(pid):
            return True
        else:
            # Stale lock: remove it
            lock_path.unlink(missing_ok=True)
            return False
    except (ValueError, OSError):
        return False


def _write_pid_lock(work_root: Path, process_name: str, pid: int) -> None:
    """Write PID lock file."""
    lock_path = work_root / ".aurion" / "locks" / f"{process_name}.pid"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_text(str(pid), encoding="utf-8")


def _remove_pid_lock(work_root: Path, process_name: str) -> None:
    """Remove PID lock file."""
    lock_path = work_root / ".aurion" / "locks" / f"{process_name}.pid"
    lock_path.unlink(missing_ok=True)


def _count_queue_items(queue_root: Path) -> Dict[str, int]:
    """Count items in queue directories (deterministic)."""
    counts = {"backlog": 0, "done": 0, "failed": 0, "no_progress": 0}
    for key in counts:
        dir_path = queue_root / key
        if dir_path.exists():
            items = sorted([p for p in dir_path.iterdir() if p.is_file() and p.name.endswith(".json")], key=lambda p: p.name)
            counts[key] = len(items)
    return counts


def _compute_progress_fingerprint(queue_root: Path, work_root: Path) -> str:
    """Compute deterministic progress fingerprint (Fix 2).
    
    Fingerprint includes:
    - sorted list of backlog file names
    - sorted list of done file names
    - sorted list of failed file names
    - oracle inbox/outbox counts (not contents)
    - roadmap done markers count
    """
    parts = []
    
    # Queue file lists (sorted, deterministic)
    for q_type in ["backlog", "done", "failed"]:
        q_dir = queue_root / q_type
        if q_dir.exists():
            files = sorted([p.name for p in q_dir.iterdir() if p.is_file() and p.name.endswith(".json")], key=lambda x: x)
            parts.append(f"{q_type}:{','.join(files)}")
        else:
            parts.append(f"{q_type}:")
    
    # Oracle inbox/outbox counts (not contents)
    oracle_root = work_root / ".aurion" / "oracle"
    inbox = oracle_root / "inbox"
    outbox = oracle_root / "outbox"
    inbox_count = len([p for p in inbox.iterdir() if p.is_file()]) if inbox.exists() else 0
    outbox_count = len([p for p in outbox.iterdir() if p.is_file() and p.name.startswith("req_")]) if outbox.exists() else 0
    parts.append(f"oracle_inbox:{inbox_count}")
    parts.append(f"oracle_outbox:{outbox_count}")
    
    # Roadmap done markers count
    done_markers_dir = work_root / ".aurion" / "status" / "done"
    done_markers_count = len([p for p in done_markers_dir.iterdir() if p.is_file() and p.name.endswith(".json")]) if done_markers_dir.exists() else 0
    parts.append(f"roadmap_done:{done_markers_count}")
    
    # Deterministic hash of fingerprint
    fingerprint_str = "|".join(parts)
    return _sha256_hex(fingerprint_str.encode("utf-8"))[:16]


def _get_oracle_counters(work_root: Path) -> Dict[str, int]:
    """Get oracle call/error counters from audit log (ROI 1: extended health metrics)."""
    audit_path = work_root / ".aurion" / "oracle" / "audit.jsonl"
    calls = 0
    errors = 0
    cache_hits = 0
    timeout_exhausted = 0
    if audit_path.exists():
        try:
            lines = audit_path.read_text(encoding="utf-8").splitlines()
            for line in lines:
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                    event_type = event.get("event_type", "")
                    if event_type == "ORACLE_ERROR":
                        errors += 1
                    elif event_type in ("ORACLE", "ORACLE_EMPTY_PATCH_RETRY_SUCCESS"):
                        calls += 1
                    elif event_type == "ORACLE_CACHE_HIT":
                        cache_hits += 1
                    elif event_type == "ORACLE_TIMEOUT_EXHAUSTED":
                        timeout_exhausted += 1
                except json.JSONDecodeError:
                    # Fallback to string matching for malformed JSON
                    if '"event_type":"ORACLE_ERROR"' in line:
                        errors += 1
                    elif '"event_type":"ORACLE"' in line or '"event_type":"ORACLE_EMPTY_PATCH_RETRY_SUCCESS"' in line:
                        calls += 1
                    elif '"event_type":"ORACLE_CACHE_HIT"' in line:
                        cache_hits += 1
                    elif '"event_type":"ORACLE_TIMEOUT_EXHAUSTED"' in line:
                        timeout_exhausted += 1
        except (OSError, UnicodeDecodeError):
            pass
    
    # ROI 1: Add timeout and exhausted totals
    timeouts_total = _get_oracle_timeouts_total(work_root)
    
    return {
        "calls": calls,
        "errors": errors,
        "timeouts_total": timeouts_total,
        "cache_hits_total": cache_hits,
        "timeout_exhausted_total": timeout_exhausted,
    }


def _get_oracle_timeouts_total(work_root: Path) -> int:
    """Count total oracle timeouts from timeout markers (TASK 5)."""
    timeouts_dir = work_root / ".aurion" / "oracle" / "timeouts"
    if not timeouts_dir.exists():
        return 0
    
    total = 0
    for timeout_file in sorted(timeouts_dir.glob("*.json")):
        if timeout_file.is_file():
            try:
                timeout_data = _read_json(timeout_file)
                total += int(timeout_data.get("timeouts", 0) or 0)
            except (OSError, json.JSONDecodeError, ValueError, TypeError, KeyError):
                pass
    
    return total


def _get_archive_error_count(work_root: Path) -> int:
    """Get ARCHIVE_ERROR count from supervisor audit log (deterministic)."""
    audit_path = work_root / ".aurion" / "logs" / "supervisor_audit.jsonl"
    errors = 0
    if audit_path.exists():
        try:
            with audit_path.open("r", encoding="utf-8") as f:
                for line in f:
                    try:
                        event = json.loads(line)
                        if event.get("event_type") == "ARCHIVE_ERROR":
                            errors += 1
                    except json.JSONDecodeError:
                        pass
        except (OSError, UnicodeDecodeError):
            pass
    return errors


def _get_roadmap_progress(work_root: Path, queue_root: Path) -> Dict[str, Any]:
    """Get roadmap progress (done_tasks/total_tasks/blocked_tasks).
    
    PART 3.3: Includes blocked_tasks (failed markers) for UX.
    """
    roadmap_state_path = work_root / ".aurion" / "status" / "roadmap_state.json"
    roadmap_state = _read_json(roadmap_state_path)
    
    done_items = set(roadmap_state.get("done_items", []))
    total_items = len(roadmap_state.get("all_items", []))
    
    # Also check queue/done for roadmap items
    done_dir = queue_root / "done"
    if done_dir.exists():
        for item_file in sorted(done_dir.iterdir(), key=lambda p: p.name):
            if item_file.is_file() and item_file.name.endswith(".json"):
                try:
                    item = _read_json(item_file)
                    item_id = item.get("id") or item.get("impulse_id")
                    if item_id and "roadmap" in item.get("tags", []):
                        done_items.add(str(item_id))
                except (OSError, json.JSONDecodeError, KeyError):
                    pass
    
    # PART 3.3: Count blocked tasks (failed markers)
    failed_markers_dir = work_root / ".aurion" / "status" / "failed"
    blocked_ids: List[str] = []
    blocked_count = 0
    if failed_markers_dir.exists():
        for marker_file in sorted(failed_markers_dir.iterdir(), key=lambda p: p.name):
            if marker_file.is_file() and marker_file.name.endswith(".json"):
                blocked_count += 1
                if len(blocked_ids) < 10:  # First 10 for sample
                    blocked_ids.append(marker_file.stem)
    blocked_ids = sorted(blocked_ids)
    
    return {
        "done_tasks": len(done_items),
        "total_tasks": total_items,
        "blocked_tasks": blocked_count,
        "blocked_ids_sample": blocked_ids,
    }


def _get_recent_run_ids(work_root: Path, max_count: int = 10) -> List[str]:
    """Get recent run IDs from work_root/runs (deterministic sorted)."""
    runs_dir = work_root / "runs"
    if not runs_dir.exists():
        return []
    
    run_dirs = sorted([p for p in runs_dir.iterdir() if p.is_dir()], key=lambda p: p.name, reverse=True)
    return [p.name for p in run_dirs[:max_count]]


def _append_audit(work_root: Path, event: Dict[str, Any]) -> None:
    """Append audit event to work_root/.aurion/logs/supervisor_audit.jsonl"""
    audit_path = work_root / ".aurion" / "logs" / "supervisor_audit.jsonl"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    with audit_path.open("a", encoding="utf-8") as f:
        f.write(line)
        f.write("\n")


def _archive_oracle_files(work_root: Path) -> None:
    """FIX E: Archive processed oracle files (deterministic).
    
    Moves processed responses from inbox to archive/inbox/
    Moves sent requests from outbox to archive/outbox/
    Writes audit events for failures (no silent pass).
    """
    oracle_root = work_root / ".aurion" / "oracle"
    inbox = oracle_root / "inbox"
    outbox = oracle_root / "outbox"
    archive_inbox = oracle_root / "archive" / "inbox"
    archive_outbox = oracle_root / "archive" / "outbox"
    
    archive_inbox.mkdir(parents=True, exist_ok=True)
    archive_outbox.mkdir(parents=True, exist_ok=True)
    
    # Archive processed responses (deterministic sorted iteration)
    processed_suffixes = [
        ".ingested",
        ".need_more_src",
        ".blocked_need_more",
        ".rejected_by_gate_src",
        ".rejected",
        ".oracle_invalid_empty_patch_after_ctx1",
        ".no_request",
        ".bad_request",
        ".gated.json",
    ]
    
    if inbox.exists():
        for resp_file in sorted([p for p in inbox.glob("*.json*") if p.is_file()], key=lambda p: p.name):
            # Check if file has been processed (has one of the suffixes)
            is_processed = any(resp_file.name.endswith(suffix) for suffix in processed_suffixes)
            if is_processed and resp_file.parent == inbox:
                archive_path = archive_inbox / resp_file.name
                # Handle conflicts deterministically: hash raw bytes, rename to {stem}.{hash12}{suffix}
                if archive_path.exists():
                    file_bytes = resp_file.read_bytes()
                    h = _sha256_hex(file_bytes)
                    # resp_file.stem for "resp_001.json.ingested" is "resp_001.json", suffix is ".ingested"
                    # We want: resp_001.json.{hash12}.ingested
                    archive_path = archive_inbox / f"{resp_file.stem}.{h[:12]}{resp_file.suffix}"
                try:
                    resp_file.rename(archive_path)
                except FileNotFoundError:
                    # Benign race: already moved by another process
                    _append_audit(work_root, {
                        "event_type": "ARCHIVE_BENIGN_RACE",
                        "file": resp_file.name,
                        "reason": "already_moved",
                        "location": "inbox",
                    })
                except OSError as e:
                    # Real error - log for forensics
                    _append_audit(work_root, {
                        "event_type": "ARCHIVE_ERROR",
                        "file": resp_file.name,
                        "error": str(e),
                        "location": "inbox",
                    })
    
    # Archive sent requests (deterministic sorted iteration)
    if outbox.exists():
        for req_file in sorted([p for p in outbox.glob("req_*.json") if p.is_file()], key=lambda p: p.name):
            # Check if request has .sent marker
            sent_marker = req_file.with_suffix(req_file.suffix + ".sent")
            if sent_marker.exists():
                archive_path = archive_outbox / req_file.name
                # Handle conflicts deterministically: hash raw bytes, rename to {stem}.{hash12}{suffix}
                if archive_path.exists():
                    req_bytes = req_file.read_bytes()
                    h = _sha256_hex(req_bytes)
                    # req_file.stem for "req_001.json" is "req_001", suffix is ".json"
                    # We want: req_001.{hash12}.json
                    archive_path = archive_outbox / f"{req_file.stem}.{h[:12]}{req_file.suffix}"
                try:
                    req_file.rename(archive_path)
                except FileNotFoundError:
                    # Benign race: already moved by another process
                    _append_audit(work_root, {
                        "event_type": "ARCHIVE_BENIGN_RACE",
                        "file": req_file.name,
                        "reason": "already_moved",
                        "location": "outbox",
                    })
                except OSError as e:
                    # Real error - log for forensics
                    _append_audit(work_root, {
                        "event_type": "ARCHIVE_ERROR",
                        "file": req_file.name,
                        "error": str(e),
                        "location": "outbox",
                    })


def _sha256_hex(data: bytes) -> str:
    """Compute SHA256 hex digest."""
    import hashlib
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _canonical_json_bytes(obj: Any) -> bytes:
    """Canonical JSON encoding."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _run_roadmap_seeder(
    repo_root: Path,
    work_root: Path,
    queue_root: Path,
    max_items: int = 5,
) -> Dict[str, Any]:
    """Run roadmap seeder."""
    try:
        from aurion.tools.roadmap_seeder import seed_roadmap_items
        
        result = seed_roadmap_items(
            repo_root=repo_root,
            work_root=work_root,
            queue_root=queue_root,
            max_items=max_items,
        )
        return {
            "created": result.get("created", 0),
            "skipped": result.get("skipped", 0),
        }
    except (ImportError, OSError, ValueError, TypeError) as e:
        return {"created": 0, "skipped": 0, "error": str(e)}


def _open_log_file(work_root: Path, process_name: str) -> tuple[Path, Any]:
    """Open log file with deterministic rotation (>10MB -> .1)."""
    logs_dir = work_root / ".aurion" / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = logs_dir / f"{process_name}.log"
    
    # Deterministic rotation: if log > 10MB, rename to .1
    if log_path.exists():
        try:
            size = log_path.stat().st_size
            if size > 10 * 1024 * 1024:  # 10MB
                rotated_path = logs_dir / f"{process_name}.log.1"
                if rotated_path.exists():
                    rotated_path.unlink()  # Only keep 1 level
                log_path.rename(rotated_path)
        except OSError:
            pass  # If rotation fails, continue with existing log
    
    # Open in append mode
    log_file = log_path.open("a", encoding="utf-8", buffering=1)  # Line buffering
    return log_path, log_file


def _start_studio_subprocess(
    repo_root: Path,
    work_root: Path,
    studio_workdir: Path,
    port: int = 8099,
    dry_run: bool = False,
    current_cycle: int = 0,
    status: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Start Studio HTTP API server as subprocess (Fix 4: cycle-based restart backoff)."""
    if dry_run:
        return {"pid": None, "alive": False, "plan": "start_studio_subprocess"}
    
    process_name = "studio"
    if _check_pid_lock(work_root, process_name):
        # Already running
        lock_path = work_root / ".aurion" / "locks" / f"{process_name}.pid"
        try:
            pid = int(lock_path.read_text(encoding="utf-8").strip())
            log_path = work_root / ".aurion" / "logs" / f"{process_name}.log"
            return {"pid": pid, "alive": True, "restarted": False, "log_path": str(log_path)}
        except (ValueError, OSError):
            pass
    
    # Fix 4: Check restart backoff (cycle-based)
    if status:
        processes = status.get("processes", {})
        studio_info = processes.get("studio", {})
        last_restart_cycle = studio_info.get("last_restart_cycle", 0)
        restart_count = studio_info.get("restart_count", 0)
        
        # Backoff: only restart if cycle - last_restart_cycle >= 2
        if current_cycle - last_restart_cycle < 2:
            # Backoff: don't restart yet
            return {"pid": None, "alive": False, "backoff": True, "restart_count": restart_count}
    
    # Start new process
    studio_workdir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "studio.http_api_cli",
        str(studio_workdir),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    
    env = os.environ.copy()
    try:
        log_path, log_file = _open_log_file(work_root, process_name)
        proc = subprocess.Popen(
            cmd,
            cwd=str(repo_root),
            env=env,
            stdout=log_file,
            stderr=log_file,
        )
        # Keep log_file handle alive (not garbage-collected)
        handle_key = f"{work_root}_{process_name}"
        _log_file_handles[handle_key] = log_file
        _write_pid_lock(work_root, process_name, proc.pid)
        
        # Fix 4: Track restart cycle
        restart_count = 0
        if status:
            processes = status.get("processes", {})
            studio_info = processes.get("studio", {})
            restart_count = studio_info.get("restart_count", 0) + 1
        
        _append_audit(work_root, {
            "event_type": "SUBPROCESS_STARTED",
            "process": "studio",
            "pid": proc.pid,
            "port": port,
            "log_path": str(log_path),
            "restart_count": restart_count,
            "cycle": current_cycle,
        })
        return {"pid": proc.pid, "alive": True, "restarted": True, "log_path": str(log_path), "_log_file": log_file, "restart_count": restart_count}
    except (OSError, ValueError, TypeError) as e:
        _append_audit(work_root, {
            "event_type": "SUBPROCESS_START_ERROR",
            "process": "studio",
            "error": str(e),
        })
        return {"pid": None, "alive": False, "error": str(e)}


def _start_game_ticker_subprocess(
    repo_root: Path,
    work_root: Path,
    game_workdir: Path,
    ticks_per_cycle: int = 1,
    dry_run: bool = False,
    current_cycle: int = 0,
    status: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Start Game ticker as subprocess (deterministic, no time.sleep, Fix 4: cycle-based restart backoff)."""
    if dry_run:
        return {"pid": None, "alive": False, "plan": "start_game_ticker_subprocess"}
    
    process_name = "game_ticker"
    if _check_pid_lock(work_root, process_name):
        # Already running
        lock_path = work_root / ".aurion" / "locks" / f"{process_name}.pid"
        try:
            pid = int(lock_path.read_text(encoding="utf-8").strip())
            log_path = work_root / ".aurion" / "logs" / f"{process_name}.log"
            return {"pid": pid, "alive": True, "restarted": False, "log_path": str(log_path)}
        except (ValueError, OSError):
            pass
    
    # Fix 4: Check restart backoff (cycle-based)
    if status:
        processes = status.get("processes", {})
        game_info = processes.get("game", {})
        last_restart_cycle = game_info.get("last_restart_cycle", 0)
        restart_count = game_info.get("restart_count", 0)
        
        # Backoff: only restart if cycle - last_restart_cycle >= 2
        if current_cycle - last_restart_cycle < 2:
            # Backoff: don't restart yet
            return {"pid": None, "alive": False, "backoff": True, "restart_count": restart_count}
    
    # Start new process (deterministic ticker: --once mode, supervisor will call it repeatedly)
    game_workdir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "clients.ticker.ticker_service",
        str(game_workdir),
        "--once",
        "--ticks",
        str(ticks_per_cycle),
    ]
    
    env = os.environ.copy()
    try:
        log_path, log_file = _open_log_file(work_root, process_name)
        proc = subprocess.Popen(
            cmd,
            cwd=str(repo_root),
            env=env,
            stdout=log_file,
            stderr=log_file,
        )
        # Keep log_file handle alive (not garbage-collected)
        handle_key = f"{work_root}_{process_name}"
        _log_file_handles[handle_key] = log_file
        _write_pid_lock(work_root, process_name, proc.pid)
        
        # Fix 4: Track restart cycle
        restart_count = 0
        if status:
            processes = status.get("processes", {})
            game_info = processes.get("game", {})
            restart_count = game_info.get("restart_count", 0) + 1
        
        _append_audit(work_root, {
            "event_type": "SUBPROCESS_STARTED",
            "process": "game_ticker",
            "pid": proc.pid,
            "ticks_per_cycle": ticks_per_cycle,
            "log_path": str(log_path),
            "restart_count": restart_count,
            "cycle": current_cycle,
        })
        return {"pid": proc.pid, "alive": True, "restarted": True, "log_path": str(log_path), "_log_file": log_file, "restart_count": restart_count}
    except (OSError, ValueError, TypeError) as e:
        _append_audit(work_root, {
            "event_type": "SUBPROCESS_START_ERROR",
            "process": "game_ticker",
            "error": str(e),
        })
        return {"pid": None, "alive": False, "error": str(e)}


def _check_process_health(work_root: Path, process_name: str) -> Dict[str, Any]:
    """Check if process is alive (Windows-safe, Fix 3)."""
    lock_path = work_root / ".aurion" / "locks" / f"{process_name}.pid"
    if not lock_path.exists():
        return {"pid": None, "alive": False}
    
    try:
        pid = int(lock_path.read_text(encoding="utf-8").strip())
        # Check if process exists (Windows-safe)
        if _pid_alive(pid):
            return {"pid": pid, "alive": True}
        else:
            # Process dead, remove stale lock
            lock_path.unlink(missing_ok=True)
            return {"pid": pid, "alive": False, "stale_lock": True}
    except (ValueError, OSError):
        return {"pid": None, "alive": False}


def _run_organism(
    queue_root: Path,
    work_root: Path,
    rounds: int,
    oracle_max: int,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Run organism live loop as subprocess (Fix 2: spawn aurion.tools.organism_live_cli)."""
    if dry_run:
        # Return plan for dry-run verification
        cmd = [
            sys.executable,
            "-m",
            "aurion.tools.organism_live_cli",
            str(queue_root),
            str(work_root),
            "--rounds",
            str(rounds),
            "--oracle-max",
            str(oracle_max),
        ]
        return {"returncode": 0, "success": True, "plan": "run_organism_subprocess", "cmd": cmd}
    
    try:
        # Fix 2: Spawn as subprocess, not direct call
        cmd = [
            sys.executable,
            "-m",
            "aurion.tools.organism_live_cli",
            str(queue_root),
            str(work_root),
            "--rounds",
            str(rounds),
            "--oracle-max",
            str(oracle_max),
        ]
        if dry_run:
            cmd.append("--dry-run")
        
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        return {"returncode": proc.returncode, "success": proc.returncode == 0}
    except (OSError, ValueError, TypeError, subprocess.TimeoutExpired) as e:
        return {"returncode": 1, "success": False, "error": str(e)}


def _run_oracle_poller(
    work_root: Path,
    *,
    model: str = "gpt-4o",
    max_per_run: int = 1,
    timeout_seconds: int = 180,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Run oracle poller as subprocess (reads outbox, writes inbox responses)."""
    cmd = [
        sys.executable,
        "-m",
        "aurion.tools.oracle_openai_poll_cli",
        str(work_root),
        "--model", model,
        "--max", str(max(1, max_per_run)),
        "--timeout-seconds", str(max(1, min(600, timeout_seconds))),
    ]
    if dry_run:
        cmd.append("--dry-run")
        return {"returncode": 0, "success": True, "plan": "run_oracle_poller_subprocess", "cmd": cmd}

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_seconds + 30)
        return {"returncode": proc.returncode, "success": proc.returncode == 0, "stdout": proc.stdout[:500]}
    except (OSError, ValueError, TypeError, subprocess.TimeoutExpired) as e:
        return {"returncode": 1, "success": False, "error": str(e)}


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Stack supervisor for Studio, Game, Organism, and Roadmap")
    ap.add_argument("--repo-root", type=Path, help="Repository root (default: parents[2] from this file)")
    # Fix 1: Support both positional (backward compatible) and flag arguments
    ap.add_argument("queue_root_positional", nargs="?", type=Path, help="Queue root (contains backlog/done/failed) - positional")
    ap.add_argument("work_root_positional", nargs="?", type=Path, help="Work root - positional")
    ap.add_argument("--queue-root", type=Path, dest="queue_root_flag", help="Queue root (contains backlog/done/failed) - flag")
    ap.add_argument("--work-root", type=Path, dest="work_root_flag", help="Work root - flag")
    ap.add_argument(
        "--enable",
        nargs="+",
        choices=["studio", "game", "organism", "oracle_poller", "roadmap"],
        required=True,
        help="Enabled components",
    )
    ap.add_argument("--mode", choices=["dev", "prod"], required=True, help="Mode: dev or prod")
    ap.add_argument("--tick-hz", type=int, default=2, help="Game tick frequency (1-60 Hz, default: 2)")
    ap.add_argument("--rounds-per-cycle", type=int, default=3, help="Organism rounds per cycle (1-10, default: 3)")
    ap.add_argument("--max-cycles", type=int, default=0, help="Max cycles (0 = infinite, default: 0)")
    ap.add_argument(
        "--budget-oracle-calls-per-cycle",
        type=int,
        default=2,
        help="Oracle call budget per cycle (default: 2)",
    )
    # ROI TASK 2: Hard budgets
    ap.add_argument(
        "--max-oracle-calls-total",
        type=int,
        default=0,
        help="Max total oracle calls (0 = unlimited, default: 0)",
    )
    ap.add_argument(
        "--max-failed-items-per-cycle",
        type=int,
        default=0,
        help="Max failed items per cycle (0 = unlimited, default: 0)",
    )
    ap.add_argument(
        "--max-consecutive-no-progress-cycles",
        type=int,
        default=0,
        help="Max consecutive no-progress cycles (0 = unlimited, default: 0)",
    )
    ap.add_argument(
        "--stop-on-archive-error",
        action="store_true",
        help="Stop if ARCHIVE_ERROR events occur",
    )
    # TASK 5: Oracle timeout budget
    ap.add_argument(
        "--max-oracle-timeouts-total",
        type=int,
        default=10,
        help="Max total oracle timeouts before stop (default: 10)",
    )
    ap.add_argument(
        "--oracle-timeout-seconds",
        type=int,
        default=180,
        help="Oracle request timeout in seconds (1-600, default: 180)",
    )
    ap.add_argument(
        "--status-path",
        type=Path,
        help="Status file path (default: <work_root>/.aurion/status/stack_status.json)",
    )
    ap.add_argument("--dry-run", action="store_true", help="Dry run mode (no network calls)")
    
    ns = ap.parse_args(argv)
    
    # Resolve paths
    if ns.repo_root is None:
        ns.repo_root = Path(__file__).resolve().parents[2]
    else:
        ns.repo_root = ns.repo_root.resolve()
    
    # Fix 1: Resolve queue_root (prefer flag, then positional)
    if ns.queue_root_flag is not None:
        ns.queue_root = ns.queue_root_flag
    elif ns.queue_root_positional is not None:
        ns.queue_root = ns.queue_root_positional
    else:
        print("ERROR: queue_root is required (positional or --queue-root flag)")
        return 1
    
    ns.queue_root = ns.queue_root.resolve()
    
    # Fix 1: Resolve work_root (prefer flag, then positional, then default)
    if ns.work_root_flag is not None:
        ns.work_root = ns.work_root_flag
    elif ns.work_root_positional is not None:
        ns.work_root = ns.work_root_positional
    else:
        ns.work_root = resolve_work_root(Path.cwd())
    
    ns.work_root = resolve_work_root(ns.work_root)
    
    if ns.status_path is None:
        ns.status_path = ns.work_root / ".aurion" / "status" / "stack_status.json"
    else:
        ns.status_path = ns.status_path.resolve()
    
    # Validate arguments
    if not (1 <= ns.tick_hz <= 60):
        print("ERROR: --tick-hz must be between 1 and 60")
        return 1
    
    if not (1 <= ns.rounds_per_cycle <= 10):
        print("ERROR: --rounds-per-cycle must be between 1 and 10")
        return 1
    
    enabled: Set[str] = set(ns.enable)
    
    # ROI 2: Write start banner to supervisor.log
    log_dir = ns.work_root / ".aurion" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "supervisor.log"
    with open(log_path, "a", encoding="utf-8", newline="\n") as log_file:
        log_file.write("=" * 80 + "\n")
        log_file.write("SUPERVISOR START\n")
        log_file.write("=" * 80 + "\n")
        log_file.write(f"repo_root: {ns.repo_root}\n")
        log_file.write(f"work_root: {ns.work_root}\n")
        log_file.write(f"queue_root: {ns.queue_root}\n")
        log_file.write(f"enabled_modules: {sorted(enabled)}\n")
        log_file.write(f"mode: {ns.mode}\n")
        log_file.write("budgets:\n")
        log_file.write(f"  --max-oracle-calls-total: {ns.max_oracle_calls_total}\n")
        log_file.write(f"  --max-failed-items-per-cycle: {ns.max_failed_items_per_cycle}\n")
        log_file.write(f"  --max-consecutive-no-progress-cycles: {ns.max_consecutive_no_progress_cycles}\n")
        log_file.write(f"  --max-oracle-timeouts-total: {ns.max_oracle_timeouts_total}\n")
        log_file.write(f"  --oracle-timeout-seconds: {ns.oracle_timeout_seconds}\n")
        log_file.write(f"  --budget-oracle-calls-per-cycle: {ns.budget_oracle_calls_per_cycle}\n")
        log_file.write(f"  --stop-on-archive-error: {ns.stop_on_archive_error}\n")
        log_file.write("=" * 80 + "\n")
    
    # Load initial status
    status = _load_status(ns.status_path)


    cycle = status.get("cycle", 0)

    # Refresh budget limits from current supervisor config (stable, deterministic integers).
    status["budget_limits"] = {
        "max_oracle_calls_total": int(ns.max_oracle_calls_total),
        "max_failed_items_per_cycle": int(ns.max_failed_items_per_cycle),
        "max_consecutive_no_progress_cycles": int(ns.max_consecutive_no_progress_cycles),
        "max_oracle_timeouts_total": int(ns.max_oracle_timeouts_total),
        "oracle_timeout_seconds": int(ns.oracle_timeout_seconds),
        "budget_oracle_calls_per_cycle": int(ns.budget_oracle_calls_per_cycle),
        "stop_on_archive_error": bool(ns.stop_on_archive_error),
    }
    
    # Main supervisor loop
    max_cycles = ns.max_cycles if ns.max_cycles > 0 else float("inf")
    cycle_count = 0
    
    try:
        while cycle_count < max_cycles:
            cycle += 1
            cycle_count += 1
            status["cycle"] = cycle
            
            print(f"[SUPERVISOR] Cycle {cycle}")
            
            # A1: Fix budget baseline - get counts_before at start of cycle (before organism runs)
            counts_before = _count_queue_items(ns.queue_root)
            
            # 1. Roadmap seed (if enabled)
            if "roadmap" in enabled:
                print("[SUPERVISOR] Running roadmap seeder...")
                roadmap_result = _run_roadmap_seeder(
                    repo_root=ns.repo_root,
                    work_root=ns.work_root,
                    queue_root=ns.queue_root,
                    max_items=5,
                )
                if roadmap_result.get("created", 0) > 0:
                    print(f"[SUPERVISOR] Roadmap seeder created {roadmap_result['created']} items")
            
            # 2. Studio server (if enabled)
            studio_info = {"pid": None, "alive": False}
            if "studio" in enabled:
                if ns.dry_run:
                    studio_info = _start_studio_subprocess(
                        repo_root=ns.repo_root,
                        work_root=ns.work_root,
                        studio_workdir=ns.work_root / "studio_work",
                        port=8099,
                        dry_run=True,
                        current_cycle=cycle,
                        status=status,
                    )
                    print("[SUPERVISOR] Studio server (dry-run: would start)")
                else:
                    studio_info = _start_studio_subprocess(
                        repo_root=ns.repo_root,
                        work_root=ns.work_root,
                        studio_workdir=ns.work_root / "studio_work",
                        port=8099,
                        dry_run=False,
                        current_cycle=cycle,
                        status=status,
                    )
                    if studio_info.get("alive"):
                        print(f"[SUPERVISOR] Studio server: PID {studio_info.get('pid')} ({'restarted' if studio_info.get('restarted') else 'running'})")
                    elif studio_info.get("backoff"):
                        print(f"[SUPERVISOR] Studio server: backoff (cycle {cycle}, last_restart {status.get('processes', {}).get('studio', {}).get('last_restart_cycle', 0)})")
                    else:
                        print("[SUPERVISOR] Studio server: failed to start")
                        if studio_info.get("error"):
                            status.setdefault("last_error", {})["studio"] = studio_info["error"]
            
            # 3. Game ticker (if enabled) - deterministic, no time.sleep
            game_info = {"pid": None, "alive": False}
            if "game" in enabled:
                ticks_per_cycle = max(1, ns.tick_hz)  # Ticks per cycle (deterministic)
                if ns.dry_run:
                    game_info = _start_game_ticker_subprocess(
                        repo_root=ns.repo_root,
                        work_root=ns.work_root,
                        game_workdir=ns.work_root / "game_work",
                        ticks_per_cycle=ticks_per_cycle,
                        dry_run=True,
                        current_cycle=cycle,
                        status=status,
                    )
                    print(f"[SUPERVISOR] Game ticker (dry-run: would start, ticks_per_cycle={ticks_per_cycle})")
                else:
                    game_info = _start_game_ticker_subprocess(
                        repo_root=ns.repo_root,
                        work_root=ns.work_root,
                        game_workdir=ns.work_root / "game_work",
                        ticks_per_cycle=ticks_per_cycle,
                        dry_run=False,
                        current_cycle=cycle,
                        status=status,
                    )
                    if game_info.get("alive"):
                        print(f"[SUPERVISOR] Game ticker: PID {game_info.get('pid')} ({'restarted' if game_info.get('restarted') else 'running'})")
                    elif game_info.get("backoff"):
                        print(f"[SUPERVISOR] Game ticker: backoff (cycle {cycle}, last_restart {status.get('processes', {}).get('game', {}).get('last_restart_cycle', 0)})")
                    else:
                        print("[SUPERVISOR] Game ticker: failed to start")
                        if game_info.get("error"):
                            status.setdefault("last_error", {})["game"] = game_info["error"]
            
            # 4. Organism live (if enabled)
            if "organism" in enabled:
                print("[SUPERVISOR] Running organism live...")
                organism_result = _run_organism(
                    queue_root=ns.queue_root,
                    work_root=ns.work_root,
                    rounds=ns.rounds_per_cycle,
                    oracle_max=ns.budget_oracle_calls_per_cycle,
                    dry_run=ns.dry_run,
                )
                if not organism_result.get("success", False):
                    error_msg = organism_result.get("error", "unknown error")
                    print(f"[SUPERVISOR] Organism failed: {error_msg}")
                    crash_count = status.get("crash_count", {})
                    crash_count["organism"] = crash_count.get("organism", 0) + 1
                    status["crash_count"] = crash_count
                    status["last_error"] = status.get("last_error", {})
                    status["last_error"]["organism"] = error_msg
            
            # 5. Oracle poller (if enabled separately)
            if "oracle_poller" in enabled:
                print("[SUPERVISOR] Running oracle poller...")
                poller_result = _run_oracle_poller(
                    work_root=ns.work_root,
                    model="gpt-4o",
                    max_per_run=int(ns.budget_oracle_calls_per_cycle),
                    timeout_seconds=int(ns.oracle_timeout_seconds),
                    dry_run=ns.dry_run,
                )
                if not poller_result.get("success"):
                    print(f"[SUPERVISOR] Oracle poller warning: {poller_result.get('error', 'non-zero exit')}")
            
            # FIX E: Archive oracle files after cycle
            _archive_oracle_files(ns.work_root)
            
            # A1: Fix budget baseline - get counts_after after organism runs
            counts_after = _count_queue_items(ns.queue_root)
            
            # Update status after cycle (including process health)
            status["counts"] = counts_after
            status["oracle"] = _get_oracle_counters(ns.work_root)
            status["roadmap"] = _get_roadmap_progress(ns.work_root, ns.queue_root)
            status["run_ids"] = _get_recent_run_ids(ns.work_root, max_count=10)
            
            # A1: Fix budget baseline - calculate failed_items_this_cycle as delta (counts_after - counts_before)
            failed_items_this_cycle = max(0, counts_after["failed"] - counts_before["failed"])
            
            # Fix 1: Calculate deltas for cycle-based budgets (for other metrics, still use prev_counts)
            prev_counts = status.get("prev_counts", {"backlog": 0, "done": 0, "failed": 0, "no_progress": 0})
            prev_oracle = status.get("prev_oracle", {"calls": 0, "errors": 0})
            
            delta_done = max(0, status["counts"]["done"] - prev_counts.get("done", 0))
            delta_no_progress = max(0, status["counts"]["no_progress"] - prev_counts.get("no_progress", 0))
            delta_oracle_calls = max(0, status["oracle"]["calls"] - prev_oracle.get("calls", 0))
            
            # Update budgets with deltas
            budgets = status.setdefault("budgets", {
                "oracle_calls_total": 0,
                "oracle_calls_this_cycle": 0,
                "failed_items_this_cycle": 0,
                "consecutive_no_progress_cycles": 0,
                "archive_errors": 0,
            })
            budgets["oracle_calls_total"] = status["oracle"]["calls"]  # Total is OK
            budgets["oracle_calls_this_cycle"] = delta_oracle_calls
            budgets["failed_items_this_cycle"] = failed_items_this_cycle  # A1: Use explicit delta
            budgets["archive_errors"] = _get_archive_error_count(ns.work_root)
            
            # Fix 2: Progress fingerprint (deterministic)
            progress_fp = _compute_progress_fingerprint(ns.queue_root, ns.work_root)
            progress = status.setdefault("progress", {"last_fingerprint": None})
            last_fp = progress.get("last_fingerprint")
            
            if last_fp == progress_fp:
                # No progress: fingerprint unchanged
                budgets["consecutive_no_progress_cycles"] = budgets.get("consecutive_no_progress_cycles", 0) + 1
            else:
                # Progress detected: reset counter
                budgets["consecutive_no_progress_cycles"] = 0
                progress["last_fingerprint"] = progress_fp
            
            # Save snapshots for next cycle
            status["prev_counts"] = dict(status["counts"])
            status["prev_oracle"] = dict(status["oracle"])
            
            # Process health (check actual process state, not just startup result)
            status["processes"] = status.get("processes", {})
            if "studio" in enabled:
                studio_health = _check_process_health(ns.work_root, "studio")
                if studio_info.get("log_path"):
                    studio_health["log_path"] = studio_info["log_path"]
                studio_health["truth_scope"] = True  # Studio is deterministic
                # Fix 4: Track restart cycle
                if studio_info.get("restarted"):
                    studio_health["last_restart_cycle"] = cycle
                    studio_health["restart_count"] = studio_info.get("restart_count", 0)
                elif "last_restart_cycle" not in studio_health:
                    studio_health["last_restart_cycle"] = 0
                    studio_health["restart_count"] = 0
                status["processes"]["studio"] = studio_health
            if "game" in enabled:
                game_health = _check_process_health(ns.work_root, "game_ticker")
                if game_info.get("log_path"):
                    game_health["log_path"] = game_info["log_path"]
                game_health["truth_scope"] = False  # Game ticker is realtime, non-truth scope
                # Fix 4: Track restart cycle
                if game_info.get("restarted"):
                    game_health["last_restart_cycle"] = cycle
                    game_health["restart_count"] = game_info.get("restart_count", 0)
                elif "last_restart_cycle" not in game_health:
                    game_health["last_restart_cycle"] = 0
                    game_health["restart_count"] = 0
                status["processes"]["game"] = game_health
            
            # ROI TASK 2: Check stop conditions
            stop_reason = None
            if ns.max_oracle_calls_total > 0 and budgets["oracle_calls_total"] >= ns.max_oracle_calls_total:
                stop_reason = "BUDGET_ORACLE_CALLS_TOTAL_EXCEEDED"
            elif ns.max_failed_items_per_cycle > 0 and budgets["failed_items_this_cycle"] >= ns.max_failed_items_per_cycle:
                stop_reason = "BUDGET_FAILED_ITEMS_PER_CYCLE_EXCEEDED"
            elif ns.max_consecutive_no_progress_cycles > 0 and budgets["consecutive_no_progress_cycles"] >= ns.max_consecutive_no_progress_cycles:
                stop_reason = "BUDGET_CONSECUTIVE_NO_PROGRESS_CYCLES_EXCEEDED"
            elif ns.stop_on_archive_error and budgets["archive_errors"] > 0:
                stop_reason = "ARCHIVE_ERROR_DETECTED"
            
            # TASK 5: ORACLE_TIMEOUT_BUDGET stop condition
            if stop_reason is None and ns.max_oracle_timeouts_total > 0:
                timeouts_total = _get_oracle_timeouts_total(ns.work_root)
                if timeouts_total >= ns.max_oracle_timeouts_total:
                    stop_reason = "ORACLE_TIMEOUT_BUDGET"
            
            # TASK D: PRODUCT_STALL stop condition (after 5 cycles, need ≥3 DONE items with valid evidence)
            if cycle >= 5 and stop_reason is None:
                done_markers_dir = ns.work_root / ".aurion" / "status" / "done"
                done_count = 0
                valid_evidence_count = 0
                
                if done_markers_dir.exists():
                    for marker_file in sorted(done_markers_dir.iterdir()):
                        if marker_file.is_file() and marker_file.name.endswith(".json"):
                            try:
                                marker = json.loads(marker_file.read_text(encoding="utf-8"))
                                evidence_list = marker.get("evidence", [])
                                if isinstance(evidence_list, list):
                                    done_count += 1
                                    # Check if at least one evidence has valid hash change
                                    for ev in evidence_list:
                                        if isinstance(ev, dict) and ev.get("criterion", "").startswith("artifact_written:"):
                                            hash_before = ev.get("hash_before")
                                            hash_after = ev.get("hash_after")
                                            if hash_after is not None:
                                                if hash_before is None or hash_before != hash_after:
                                                    valid_evidence_count += 1
                                                    break
                            except (OSError, json.JSONDecodeError, KeyError):
                                pass
                
                if done_count < 3 or valid_evidence_count < 3:
                    stop_reason = "PRODUCT_STALL"
            
            if stop_reason:
                status["stop_reason"] = stop_reason
                status["status"] = "STOPPED"
                _save_status(ns.status_path, status)
                print(f"[SUPERVISOR] Stopping: {stop_reason}")
                return 0
            
            # Save status (deterministic)
            _save_status(ns.status_path, status)
            
            # YES SOURCE OF TRUTH V1: Write scoreboard SSOT after each cycle
            try:
                from aurion.ops.scoreboard_v1 import write_scoreboard
                import hashlib
                scoreboard_path = write_scoreboard(
                    repo_root=ns.repo_root,
                    work_root=ns.work_root,
                    queue_root=ns.queue_root,
                )
                # Add scoreboard_hash to stack_status.json
                if scoreboard_path.exists():
                    scoreboard_bytes = scoreboard_path.read_bytes()
                    scoreboard_hash = hashlib.sha256(scoreboard_bytes).hexdigest()
                    status["scoreboard_hash"] = scoreboard_hash
                    _save_status(ns.status_path, status)
            except (OSError, ImportError, ValueError, TypeError, KeyError) as e:
                # Scoreboard write failed, but don't crash supervisor
                print(f"[SUPERVISOR] Warning: scoreboard write failed: {e}")
            
            print(f"[SUPERVISOR] Cycle {cycle} complete. Status saved to {ns.status_path}")
            
            # Invariant breach checks (game-state level, distinct from budget limits above).
            # Read the scoreboard that was just written and check critical invariants.
            if stop_reason is None:
                try:
                    sb_path = ns.work_root / ".aurion" / "status" / "scoreboard.json"
                    if sb_path.exists():
                        sb = json.loads(sb_path.read_text(encoding="utf-8"))
                        # Nondeterminism is a hard stop: byte-identical outputs are a contract.
                        if sb.get("nondeterminism_report_ok") is False:
                            stop_reason = "INVARIANT_NONDETERMINISM_BREACH"
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
                    pass

            if stop_reason:
                status["stop_reason"] = stop_reason
                status["status"] = "STOPPED"
                _save_status(ns.status_path, status)
                print(f"[SUPERVISOR] Stopping: {stop_reason}")
                return 0

            if cycle_count >= max_cycles:
                print(f"[SUPERVISOR] Reached max cycles ({max_cycles})")
                break
    
    except KeyboardInterrupt:
        print("[SUPERVISOR] Interrupted by user")
        return 0
    except (OSError, ValueError, TypeError, KeyError) as e:
        print(f"[SUPERVISOR] Fatal error: {e}")
        return 1
    
    print("[SUPERVISOR] Supervisor stopped cleanly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
