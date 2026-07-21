"""Unified Guardian Invariant Runner.

Runs all guardian checks in a unified way and aggregates results.
Supports fail modes: warn, freeze, snapshot.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps


# P36 (2026-07-21): the leaderboard-stagnation check re-reads the whole market/
# wallet ledger every tick (compute_dominance_metrics -> compute_wallet_balances
# folds the full append-only journal), so tick time grows O(ledger size) — measured
# 163ms fresh -> 3.8s at 84k ledger lines, the owner's "click and nothing happens".
# The check carries a 1000-tick window yet ran 1000x per window; gate it to run once
# per this cadence. Detection latency grows by at most this many ticks (10% of the
# 1000-tick window). This is the interim; the real fix is the O(1) wallet snapshot
# (P36 follow-up). Only WHEN the guardian runs changes — never WHAT it computes.
# The check writes only to ops/ (leaderboard_snapshots, stagnation_alert), so gating
# it does not move golden-hashed truth.
_STAGNATION_CADENCE_TICKS = 100


def run_all_guardians(
    workdir: str,
    *,
    fail_mode: str = "warn",
    tick: int = None,
) -> Dict[str, Any]:
    """Run all guardian checks and aggregate results.
    
    Args:
        workdir: Work directory path
        fail_mode: "warn" (default), "freeze", or "snapshot"
    
    Returns:
        {
            "ok": bool,
            "checks": {
                "keys": {"ok": true},
                "stagnation": {"stagnant": false},
                "economy": {"ok": true}
            },
            "violations": [],
            "warnings": [],
        }
    """
    wd = Path(workdir)
    results: Dict[str, Any] = {
        "ok": True,
        "checks": {},
        "violations": [],
        "warnings": [],
    }
    
    # 1. Keys invariant check
    try:
        from game.mvp.guardian_keys import check_keys_invariant
        keys_result = check_keys_invariant(str(workdir))
        results["checks"]["keys"] = keys_result
        if not keys_result.get("ok"):
            results["ok"] = False
            violations = keys_result.get("violations", [])
            if isinstance(violations, list):
                results["violations"].extend(violations)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Explicit error record (no silent swallow)
        error_record = {
            "check": "keys",
            "error": str(e),
            "type": type(e).__name__,
            "severity": "error",
        }
        results["warnings"].append(error_record)
        results["ok"] = False
        _write_guardian_error(workdir, "keys_check_failed", str(e), type(e).__name__)
    
    # 2. Stagnation check — gated to _STAGNATION_CADENCE_TICKS (see P36 note above).
    # tick is None only from callers that don't pass it (tests / one-shot runs): keep
    # the old every-run behaviour there so nothing that relied on it regresses.
    try:
        if (tick is None) or (int(tick) % _STAGNATION_CADENCE_TICKS == 0):
            from game.mvp.season_dominance import check_stagnation
            stagnation_result = check_stagnation(str(workdir), window_ticks=1000)
            results["checks"]["stagnation"] = stagnation_result
            if stagnation_result.get("stagnant"):
                results["warnings"].append({
                    "check": "stagnation",
                    "reason": stagnation_result.get("reason", "unknown"),
                    "severity": "warning",
                })
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Explicit error record (no silent swallow)
        error_record = {
            "check": "stagnation",
            "error": str(e),
            "type": type(e).__name__,
            "severity": "error",
        }
        results["warnings"].append(error_record)
        _write_guardian_error(workdir, "stagnation_check_failed", str(e), type(e).__name__)
    
    # 3. Economy invariants (if available)
    try:
        from game.mvp.economy_invariants import check_economy_invariants
        economy_result = check_economy_invariants(str(workdir))
        results["checks"]["economy"] = economy_result
        if not economy_result.get("ok"):
            results["ok"] = False
            violations = economy_result.get("violations", [])
            if isinstance(violations, list):
                results["violations"].extend(violations)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Economy invariants are optional, but still record errors explicitly
        error_record = {
            "check": "economy",
            "error": str(e),
            "type": type(e).__name__,
            "severity": "warning",
            "note": "economy_invariants is optional module",
        }
        results["warnings"].append(error_record)
        _write_guardian_error(workdir, "economy_check_failed", str(e), type(e).__name__)
    
    # Note: Freeze functionality is separated - this is offline guardian only
    # Freeze should be called explicitly via separate command/tool, not automatically here
    if fail_mode == "snapshot" and not results["ok"]:
        # Create snapshot (delegated to organism)
        results["snapshot_requested"] = True
    
    # Write report to ops/ (using canonical JSON)
    ops_dir = wd / "ops"
    ops_dir.mkdir(parents=True, exist_ok=True)
    report_path = ops_dir / "guardian_report.json"
    try:
        report_path.write_text(
            canonical_dumps(results) + "\n",
            encoding="utf-8",
        )
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        # Explicit error record (no silent swallow)
        _write_guardian_error(workdir, "guardian_report_write_failed", str(e), type(e).__name__)
        raise AssertionError("GUARDIAN_UNIFIED_REPORT_WRITE_FAILED") from e
    
    return results


def _write_guardian_error(workdir: str, error_code: str, detail: str, error_type: str) -> None:
    """Write guardian error to ops/guardian_errors.jsonl (deterministic error reporting)."""
    wd = Path(workdir)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "guardian_errors.jsonl"
    
    # Get current tick
    tick = 0
    world_path = wd / "world.json"
    if world_path.exists():
        try:
            world = json.loads(world_path.read_text(encoding="utf-8"))
            tick = int(world.get("tick", 0) or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
            raise AssertionError("GUARDIAN_UNIFIED_TICK_LOAD_FAILED") from e
    
    error_entry = {
        "schema": "guardian_error_v1",
        "tick": int(tick),
        "error_code": str(error_code),
        "detail": str(detail),
        "error_type": str(error_type),
    }
    
    try:
        with p.open("a", encoding="utf-8") as f:
            f.write(canonical_dumps(error_entry) + "\n")
        
        # Bounded tail
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError, TypeError, UnicodeDecodeError):
            return
        if len(lines) > 1000:
            tail = "\n".join(lines[-1000:]) + "\n"
            p.write_text(tail, encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("GUARDIAN_UNIFIED_ERROR_LOG_WRITE_FAILED") from e


def freeze_world(workdir: str, reason: str) -> Dict[str, Any]:
    """Explicit freeze command (separated from guardian checks).
    
    This should be called explicitly, not automatically by guardian.
    """
    wd = Path(workdir)
    wpath = wd / "world.json"
    
    if not wpath.exists():
        return {"ok": False, "error": "world.json_not_found"}
    
    try:
        wdoc = json.loads(wpath.read_text(encoding="utf-8"))
        wdoc["frozen"] = True
        wdoc["freeze_reason"] = str(reason)
        wpath.write_text(canonical_dumps(wdoc) + "\n", encoding="utf-8")
        return {"ok": True, "frozen": True, "reason": str(reason)}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        return {"ok": False, "error": str(e), "type": type(e).__name__}
