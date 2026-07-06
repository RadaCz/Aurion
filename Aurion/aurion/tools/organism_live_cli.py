"""aurion.tools.organism_live_cli

OPS orchestrator for the "living organism" loop.

Goal:
  With only OPENAI_API_KEY set in the environment, run a single command that "lives":
    - executes backlog items (may generate oracle requests on failure)
    - sends oracle requests (outbox -> OpenAI -> inbox)
    - ingests oracle responses (inbox -> queue/backlog)
    - executes again

  This is a bounded loop; truth/authority stays in backlog_loop_cli.

This module is OPS scope: it performs network IO by calling oracle_openai_poll_cli.
Truth/authority remains in backlog_loop_cli.

Usage:
  python -m aurion.tools.organism_live_cli <queue_root> <work_root> --max 10 --oracle-max 2 --rounds 3

Notes:
  - If backlog is empty, use backlog_loop_cli --seed-sample N before running.
  - Network IO stays in oracle poll; apply/test/verdict remain deterministic.
  - Determinism is preserved by keeping all nondeterministic IO in the oracle poll step,
    while apply/test/verdict remain deterministic.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from aurion.tools.work_root_resolver import resolve_work_root


def _has_backlog_items(queue_root: Path) -> bool:
    bp = queue_root / "backlog"
    if not bp.exists():
        return False
    return any(p.is_file() and p.name.lower().endswith(".json") for p in bp.iterdir())


def _has_outbox_items(work_root: Path) -> bool:
    outbox = work_root / ".aurion" / "oracle" / "outbox"
    if not outbox.exists():
        return False
    # Check for req_*.json or req_*.json.sent files (deterministic sorted iteration)
    for p in sorted(outbox.iterdir(), key=lambda p: p.name):
        if p.is_file() and p.name.startswith("req_") and (p.name.endswith(".json") or p.name.endswith(".json.sent")):
            return True
    return False


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("queue_root", help="Path to queue/ (contains backlog/done/failed)")
    ap.add_argument("work_root", help="Work root used by backlog loop")
    ap.add_argument("--max", type=int, default=10, help="Max backlog items to process per run")
    ap.add_argument("--oracle-max", type=int, default=2, help="Max oracle requests to send per run")
    ap.add_argument("--rounds", type=int, default=3, help="Bounded live rounds (run -> oracle -> ingest -> run)")
    ap.add_argument("--model", default="gpt-5", help="OpenAI model id (Responses API)")
    ap.add_argument("--max-attempts", type=int, default=3, help="Max oracle attempts per request/diff")
    ap.add_argument("--max-same-bundle", type=int, default=2, help="Max repeated identical oracle bundle per diff")
    ap.add_argument("--dry-run", action="store_true", help="Do not call network; only run backlog sync+process")
    ns = ap.parse_args(argv)

    work_root_path = resolve_work_root(Path(ns.work_root))
    work_root = str(work_root_path)
    queue_root_path = Path(ns.queue_root)

    from aurion.tools.backlog_loop_cli import main as backlog_main
    from aurion.tools.oracle_openai_poll_cli import main as oracle_poll

    rounds = int(ns.rounds)
    if rounds < 1:
        rounds = 1
    if rounds > 10:
        rounds = 10

    # Run summary tracking
    summary: Dict[str, Any] = {
        "steps_total": 0,
        "oracle_calls": 0,
        "oracle_errors": 0,
        "policy_rejects": 0,
        "done": 0,
        "failed": 0,
        "no_progress": 0,
        "stop_reason": None,
    }
    
    # V48: If backlog is empty, generate impulses before starting
    # TASK 4: But only if no META items exist
    if not _has_backlog_items(queue_root_path):
        # Check for META items first (they have priority)
        backlog_dir = queue_root_path / "backlog"
        has_meta_items = False
        if backlog_dir.exists():
            meta_items = list(backlog_dir.glob("META_EVIDENCE_*.json"))
            has_meta_items = len(meta_items) > 0
        
        # Only generate impulses if no META items exist
        if not has_meta_items:
            try:
                from aurion.tools.impulse_generator import generate_impulses, write_impulses_to_backlog
                
                # Determine repo root (assume we're running from repo root or can infer it)
                repo_root = Path(__file__).resolve().parents[2]
                
                # Check for gold baseline pointer (optional)
                gold_baseline_path = None
                gold_dir = repo_root / "gold"
                if gold_dir.exists():
                    latest_file = gold_dir / "latest.txt"
                    if latest_file.exists():
                        gold_baseline_path = latest_file
                
                # Generate impulses
                impulses = generate_impulses(
                    repo_root=repo_root,
                    work_root=work_root_path,
                    gold_baseline_path=gold_baseline_path,
                    max_impulses=3,
                )
                
                if impulses:
                    backlog_dir.mkdir(parents=True, exist_ok=True)
                    created = write_impulses_to_backlog(
                        impulses=impulses,
                        backlog_dir=backlog_dir,
                    )
                    if created:
                        print(f"[AURION] Generated {len(created)} impulse work items")
                    else:
                        summary["stop_reason"] = "IDLE: no backlog and no impulses generated"
                        print(f"[AURION] {summary['stop_reason']}")
                        print(json.dumps({"run_summary": summary}, ensure_ascii=False, sort_keys=True))
                        return 0
                else:
                    summary["stop_reason"] = "IDLE: no backlog and no impulses generated"
                    print(f"[AURION] {summary['stop_reason']}")
                    print(json.dumps({"run_summary": summary}, ensure_ascii=False, sort_keys=True))
                    return 0
            except (ImportError, OSError, ValueError, TypeError) as e:
                # If impulse generator fails, continue without it (backward compatibility)
                print(f"[AURION] Impulse generator unavailable: {e}")

    # Live bounded loop: run backlog (may generate outbox) -> poll -> ingest -> run ...
    for step in range(rounds):
        summary["steps_total"] = step + 1
        
        # FIX 6: If backlog is empty, generate impulses repeatedly (not just once)
        if not _has_backlog_items(queue_root_path):
            # Check for .blocked_need_more files in inbox
            oracle_root = work_root_path / ".aurion" / "oracle"
            inbox = oracle_root / "inbox"
            archive_inbox = oracle_root / "archive" / "inbox"
            has_blocked_need_more = False
            has_oracle_invalid_empty_patch = False
            blocked_need_more_files = []
            if inbox.exists():
                for p in sorted(inbox.iterdir(), key=lambda p: p.name):
                    if p.is_file() and p.name.endswith(".blocked_need_more"):
                        has_blocked_need_more = True
                        blocked_need_more_files.append(p)
                    elif p.is_file() and ".oracle_invalid_empty_patch_after_ctx1" in p.name:
                        has_oracle_invalid_empty_patch = True
            
            # FIX F: Check archive too
            if archive_inbox.exists():
                for p in sorted(archive_inbox.iterdir(), key=lambda p: p.name):
                    if p.is_file() and ".oracle_invalid_empty_patch_after_ctx1" in p.name:
                        has_oracle_invalid_empty_patch = True
            
            if has_blocked_need_more:
                # FIX F: If .oracle_invalid_empty_patch exists, don't generate META
                if has_oracle_invalid_empty_patch:
                    # Oracle invalid empty patch exists - skip META generation
                    pass
                else:
                    # Check if new outbox request exists for same base_request_id
                    outbox = oracle_root / "outbox"
                    has_new_outbox_request = False
                    if outbox.exists():
                        for blocked_file in blocked_need_more_files:
                            # Extract base_request_id from blocked file name
                            blocked_name = blocked_file.name
                            if "resp_" in blocked_name:
                                # Extract request_id from resp_<request_id>.*
                                parts = blocked_name.split(".")
                                if len(parts) > 0:
                                    resp_part = parts[0]
                                    if resp_part.startswith("resp_"):
                                        base_request_id = resp_part[5:]  # Remove "resp_" prefix
                                        # Remove _ctx1 suffix if present
                                        base_request_id = base_request_id.rsplit("_ctx1", 1)[0]
                                        # Check for new outbox request
                                        for outbox_file in sorted(outbox.glob(f"req_{base_request_id}*.json*"), key=lambda p: p.name):
                                            if outbox_file.is_file() and not outbox_file.name.endswith(".sent"):
                                                has_new_outbox_request = True
                                                break
                                        if has_new_outbox_request:
                                            break
                    
                    # FIX D: Check if META already exists (dedupe)
                    backlog_dir = queue_root_path / "backlog"
                    done_dir = queue_root_path / "done"
                    failed_dir = queue_root_path / "failed"
                    meta_exists = False
                    for check_dir in [backlog_dir, done_dir, failed_dir]:
                        if check_dir.exists():
                            for meta_file in sorted(check_dir.glob("*META_EVIDENCE*.json"), key=lambda p: p.name):
                                if meta_file.is_file():
                                    try:
                                        meta_item = json.loads(meta_file.read_text(encoding="utf-8"))
                                        if meta_item.get("type") == "META_EVIDENCE_IMPROVEMENT":
                                            meta_exists = True
                                            break
                                    except (OSError, json.JSONDecodeError):
                                        continue
                        if meta_exists:
                            break
                    
                    # Generate META only if no oracle_invalid_empty_patch, no new outbox request, and no existing META
                    if not has_oracle_invalid_empty_patch and not has_new_outbox_request and not meta_exists:
                        try:
                            from aurion.tools.oracle_queue import _create_meta_evidence_improvement_item
                            backlog_dir.mkdir(parents=True, exist_ok=True)
                            # Create a dummy ctx1_no_accept_requests for blocked context stalemate
                            meta_item = _create_meta_evidence_improvement_item(
                                ctx1_no_accept_requests=[{
                                    "request_id": "blocked_context_stalemate",
                                    "base_request_id": "blocked_context_stalemate",
                                    "gate_decisions": [],
                                    "policy_rejected": [],
                                    "context_request": None,
                                }],
                                queue_root=queue_root_path,
                                work_root=work_root_path,
                            )
                            if meta_item is not None:
                                print("[AURION] Generated META_EVIDENCE work item for blocked_context_stalemate")
                        except (ImportError, OSError, ValueError, TypeError) as e:
                            print(f"[AURION] META_EVIDENCE generator unavailable: {e}")
            else:
                # Generate regular impulses (max 3)
                try:
                    from aurion.tools.impulse_generator import generate_impulses, write_impulses_to_backlog
                    
                    repo_root = Path(__file__).resolve().parents[2]
                    
                    gold_baseline_path = None
                    gold_dir = repo_root / "gold"
                    if gold_dir.exists():
                        latest_file = gold_dir / "latest.txt"
                        if latest_file.exists():
                            gold_baseline_path = latest_file
                    
                    impulses = generate_impulses(
                        repo_root=repo_root,
                        work_root=work_root_path,
                        gold_baseline_path=gold_baseline_path,
                        max_impulses=3,
                    )
                    
                    if impulses:
                        backlog_dir = queue_root_path / "backlog"
                        backlog_dir.mkdir(parents=True, exist_ok=True)
                        created = write_impulses_to_backlog(
                            impulses=impulses,
                            backlog_dir=backlog_dir,
                        )
                        if created:
                            print(f"[AURION] Generated {len(created)} impulse work items")
                except (ImportError, OSError, ValueError, TypeError) as e:
                    print(f"[AURION] Impulse generator unavailable: {e}")
        
        rc_run = int(
            backlog_main(
                [
                    "prog",
                    ns.queue_root,
                    work_root,
                    "--oracle-sync",
                    "--max",
                    str(int(ns.max)),
                ]
            )
        )

        # YES SOURCE OF TRUTH V1: Use SSOT metrics from scoreboard
        try:
            from aurion.ops.scoreboard_v1 import compute_scoreboard
            repo_root = Path(__file__).resolve().parents[2]
            scoreboard = compute_scoreboard(
                repo_root=repo_root,
                work_root=work_root_path,
                queue_root=queue_root_path,
            )
            summary["done"] = scoreboard.get("queue_counts", {}).get("done", 0)
            summary["failed"] = scoreboard.get("queue_counts", {}).get("failed", 0)
            summary["no_progress"] = scoreboard.get("queue_counts", {}).get("no_progress", 0)
            summary["oracle_responses_unprocessed_total"] = scoreboard.get("oracle", {}).get("responses_unprocessed_total", 0)
            summary["oracle_responses_processed_total"] = scoreboard.get("oracle", {}).get("responses_processed_total", 0)
        except (OSError, ImportError, ValueError, TypeError, KeyError):
            # Fallback to file counting if scoreboard unavailable
            done_dir = queue_root_path / "done"
            failed_dir = queue_root_path / "failed"
            no_progress_dir = queue_root_path / "no_progress"
            if done_dir.exists():
                summary["done"] = len([p for p in done_dir.iterdir() if p.is_file() and p.name.endswith(".json")])
            if failed_dir.exists():
                summary["failed"] = len([p for p in failed_dir.iterdir() if p.is_file() and p.name.endswith(".json")])
            if no_progress_dir.exists():
                summary["no_progress"] = len([p for p in no_progress_dir.iterdir() if p.is_file() and p.name.endswith(".json")])
        
        # YES SOURCE OF TRUTH V1: Count policy_rejects from failed items with policy_reject suffix
        policy_rejects = 0
        failed_dir = queue_root_path / "failed"
        if failed_dir.exists():
            for p in failed_dir.iterdir():
                if p.is_file() and p.name.endswith(".json"):
                    if "policy_reject" in p.name.lower() or "policy" in p.name.lower():
                        policy_rejects += 1
        summary["policy_rejects"] = policy_rejects
        
        # YES SOURCE OF TRUTH V1: Count oracle_errors from audit or timeout_exhausted files
        oracle_errors = 0
        # Count .oracle_timeout_exhausted files
        oracle_inbox = work_root_path / ".aurion" / "oracle" / "inbox"
        if oracle_inbox.exists():
            oracle_errors += len(list(oracle_inbox.glob("*.oracle_timeout_exhausted")))
        # Count ORACLE_*_FAIL audit events
        audit_path = work_root_path / ".aurion" / "oracle" / "audit.jsonl"
        if audit_path.exists():
            try:
                with open(audit_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            event = json.loads(line)
                            if isinstance(event, dict):
                                code = event.get("code", "")
                                if isinstance(code, str) and "ORACLE" in code and "FAIL" in code:
                                    oracle_errors += 1
                        except (json.JSONDecodeError, ValueError, TypeError):
                            continue
            except (OSError, UnicodeDecodeError):
                pass
        summary["oracle_errors"] = oracle_errors
        
        # FIX 5: Count policy_reject files in failed directory (deterministic sorted iteration)
        if failed_dir.exists():
            policy_rejects_count = 0
            for p in sorted(failed_dir.iterdir(), key=lambda p: p.name):
                if p.is_file() and "policy_reject" in p.name.lower():
                    policy_rejects_count += 1
            summary["policy_rejects"] = policy_rejects_count
        
        # If backlog is empty and no outbox exists, stop early.
        # This prevents noisy NO_BACKLOG/NO_OUTBOX loops.
        if (not _has_backlog_items(queue_root_path)) and (not _has_outbox_items(work_root_path)):
            summary["stop_reason"] = "IDLE: no backlog and no outbox"
            print(f"[AURION] {summary['stop_reason']}")
            print(json.dumps({"run_summary": summary}, ensure_ascii=False, sort_keys=True))
            return 0
        
        # Always try polling after a run (the run may have produced outbox requests).
        if not ns.dry_run:
            # Oracle step is nondeterministic (network) and must never block truth loop.
            # If oracle call fails, we print diagnostics and continue; truth run already happened.
            try:
                summary["oracle_calls"] += 1
                rc_oracle = int(
                    oracle_poll(
                        [
                            work_root,
                            "--model",
                            str(ns.model),
                            "--max",
                            str(int(ns.oracle_max)),
                            "--max-attempts",
                            str(int(ns.max_attempts)),
                            "--max-same-bundle",
                            str(int(ns.max_same_bundle)),
                        ]
                    )
                )
                # Check for oracle errors in audit log
                audit_path = work_root_path / ".aurion" / "oracle" / "audit.jsonl"
                if audit_path.exists():
                    with audit_path.open("r", encoding="utf-8") as f:
                        lines = f.readlines()
                        summary["oracle_errors"] = len([l for l in lines if '"event_type":"ORACLE_ERROR"' in l])
            except (RuntimeError, ValueError, OSError) as e:
                # Do not spam repeated oracle calls in subsequent rounds.
                # If oracle is failing (schema/config/network), stop cleanly after reporting.
                summary["oracle_errors"] += 1
                summary["stop_reason"] = f"STOP: oracle_error_budget_exhausted ({summary['oracle_errors']} errors)"
                print(f"[AURION] ORACLE_ERROR: {e}")
                print(json.dumps({"run_summary": summary}, ensure_ascii=False, sort_keys=True))
                return 0
            if rc_oracle != 0:
                summary["stop_reason"] = f"STOP: oracle_poll_returned_{rc_oracle}"
                print(json.dumps({"run_summary": summary}, ensure_ascii=False, sort_keys=True))
                return rc_oracle

        # One more ingestion-only run (cheap) to pull inbox into backlog before next round.
        _ = int(
            backlog_main(
                [
                    "prog",
                    ns.queue_root,
                    work_root,
                    "--oracle-sync",
                    "--status",
                ]
            )
        )

        # If nothing left in backlog, we're done.
        # We rely on backlog_loop_cli printing NO_BACKLOG and exiting quickly.
        if rc_run == 0:
            # FREEZE or clean success; still allow additional rounds if user wants,
            # but default rounds are small.
            pass
    
    # Normal completion after all rounds
    if summary["stop_reason"] is None:
        summary["stop_reason"] = "STOP: max_rounds_completed"
    
    print(json.dumps({"run_summary": summary}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
