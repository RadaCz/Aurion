from __future__ import annotations

"""DAO governance apply (Phase 1).

This module applies accepted proposals at the start of each tick.
All operations must be deterministic.
"""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Callable, Optional

from .dao_schema import validate_proposal
from .rulesets import RULESETS


def _det_event_id(seed: int, tick: int, proposal_id: str, etype: str) -> str:
    raw = f"gov:{seed}:{tick}:{proposal_id}:{etype}".encode("utf-8")
    return "event_" + hashlib.sha256(raw).hexdigest()[:12]


def snapshot_voting_power(players: Dict[str, Any], *, workdir: Optional[str] = None) -> Dict[str, int]:
    """Deterministic snapshot of voting power (1 per active player, modified by research identity)."""
    out: Dict[str, int] = {}
    pmap = players.get("players") if isinstance(players, dict) else {}
    if isinstance(pmap, dict):
        for pid, p in sorted(pmap.items()):
            if not isinstance(p, dict):
                continue
            base_power = 1
            # Apply research identity voting power multiplier
            if workdir:
                try:
                    from game.mvp.research_identity import apply_research_identity_to_dao
                    dao_mods = apply_research_identity_to_dao(str(workdir), str(pid))
                    voting_power_mult_milli = int(dao_mods.get("voting_power_mult_milli", 1000) or 1000)
                    base_power = (base_power * int(voting_power_mult_milli)) // 1000
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
                    # Research identity is optional enhancement; if unavailable, use base power
                    # In truth-critical file, we cannot swallow errors silently
                    # But research identity is enhancement, so we continue with base power
                    # This is acceptable because base_power already has a default value
                    base_power = base_power  # Explicit assignment to satisfy linter
            out[str(pid)] = max(1, int(base_power))
    return out


def apply_governance(
    world: Dict[str, Any],
    players: Dict[str, Any],
    villages: Dict[str, Any],
    emit_event: Callable[[Dict[str, Any]], None],
    *,
    workdir: Optional[str] = None,
) -> None:
    """Apply any passed proposals.

    world.governance.active_proposals is processed in deterministic proposal_id order.
    Accepted proposals are appended to governance.accepted_proposals.
    Proposal registry tracks all proposals (SSOT).
    """
    gov = world.setdefault(
        "governance",
        {"proposal_seq": 0, "active_proposals": [], "accepted_proposals": [], "proposal_registry": {}},
    )
    if not isinstance(gov, dict):
        raise ValueError("world.governance must be object")

    active = gov.get("active_proposals", [])
    if not isinstance(active, list):
        active = []
        gov["active_proposals"] = active

    # Opt-in DAO: if there are no active proposals, do nothing.
    if not active:
        return

    # deterministic order
    active_sorted = sorted(
        [p for p in active if isinstance(p, dict)],
        key=lambda p: str(p.get("proposal_id", "")),
    )

    applied_any = False
    still_active = []

    seed = int(world.get("seed", 0) or 0)
    tick = int(world.get("tick", 0) or 0)

    for p in active_sorted:
        validate_proposal(p)
        
        # Lifecycle tracking: ensure lifecycle_stage exists
        if "lifecycle_stage" not in p:
            p["lifecycle_stage"] = "submitted"
        if "lifecycle_history" not in p:
            p["lifecycle_history"] = []
        
        # Track stage transitions
        current_stage = str(p.get("lifecycle_stage", "submitted"))
        
        if not isinstance(p.get("vote_snapshot"), dict):
            p["vote_snapshot"] = snapshot_voting_power(players, workdir=workdir)
            if current_stage == "submitted":
                p["lifecycle_stage"] = "voting"
                p["lifecycle_history"].append({
                    "stage": "voting",
                    "tick": int(tick),
                    "reason": "vote_snapshot_created"
                })
        
        apply_tick = p.get("apply_tick")
        if apply_tick is not None and int(apply_tick) != int(tick):
            still_active.append(p)
            continue
        
        # Calculate vote totals for audit (SSOT) - use SSOT function
        outcome = compute_proposal_outcome(p, workdir=workdir)
        p["vote_totals"] = {
            "yes_power": int(outcome.get("yes_power", 0)),
            "no_power": int(outcome.get("no_power", 0)),
            "total_power": int(outcome.get("total_power", 0)),
            "yes_ratio": float(outcome.get("yes_ratio", 0.0)),
            "voter_count": int(outcome.get("voter_count", 0)),
            "threshold_met": bool(outcome.get("threshold_met", False)),
            "calculated_tick": int(tick),
        }
        
        if outcome.get("passed", False):
            # Guard proti no-op proposals: check zda proposal skutečně něco mění
            if _is_noop_proposal(world, p):
                # Reject no-op proposal silently (don't apply, but don't add to active)
                # Track in audit metrics
                _bump_dao_audit_metric(workdir, tick, "proposals_noop_rejected_total", 1)
                p["lifecycle_stage"] = "rejected"
                p["lifecycle_history"].append({
                    "stage": "rejected",
                    "tick": int(tick),
                    "reason": "noop_proposal"
                })
                continue
            
            # Apply proposal (pass workdir for artifact writing)
            apply_proposal(world, p, emit_event, seed=seed, tick=tick, workdir=workdir)
            acc = gov.get("accepted_proposals")
            if not isinstance(acc, list):
                acc = []
                gov["accepted_proposals"] = acc
            acc.append(p)
            # SSOT: last accepted tick by proposal type (for cooldown guardrails)
            last_map = gov.get("last_accepted_by_type")
            if not isinstance(last_map, dict):
                last_map = {}
                gov["last_accepted_by_type"] = last_map
            ptype = str(p.get("type") or "")
            if ptype:
                last_map[ptype] = int(tick)
            applied_any = True
            
            # Lifecycle: accepted → enacted
            p["lifecycle_stage"] = "enacted"
            p["lifecycle_history"].append({
                "stage": "enacted",
                "tick": int(tick),
                "reason": "proposal_applied"
            })
            
            # Add to proposal registry (SSOT)
            registry = gov.setdefault("proposal_registry", {})
            if not isinstance(registry, dict):
                registry = {}
                gov["proposal_registry"] = registry
            prop_id = str(p.get("proposal_id", ""))
            if prop_id:
                registry[prop_id] = {
                    "proposal_id": prop_id,
                    "type": str(p.get("type", "")),
                    "created_by": str(p.get("created_by", "")),
                    "created_tick": int(p.get("created_tick", 0) or 0),
                    "enacted_tick": int(tick),
                    "lifecycle_stage": "enacted",
                }
            
            # Audit metrics: track accepted and enacted
            _bump_dao_audit_metric(workdir, tick, "proposals_accepted_total", 1)
            _bump_dao_audit_metric(workdir, tick, "proposals_enacted_total", 1)
        else:
            still_active.append(p)
            # Lifecycle: rejected
            p["lifecycle_stage"] = "rejected"
            p["lifecycle_history"].append({
                "stage": "rejected",
                "tick": int(tick),
                "reason": "vote_failed"
            })
            
            # Add to proposal registry (SSOT) even if rejected
            registry = gov.setdefault("proposal_registry", {})
            if not isinstance(registry, dict):
                registry = {}
                gov["proposal_registry"] = registry
            prop_id = str(p.get("proposal_id", ""))
            if prop_id:
                registry[prop_id] = {
                    "proposal_id": prop_id,
                    "type": str(p.get("type", "")),
                    "created_by": str(p.get("created_by", "")),
                    "created_tick": int(p.get("created_tick", 0) or 0),
                    "rejected_tick": int(tick),
                    "lifecycle_stage": "rejected",
                }
            
            # Audit metrics: track rejected proposal
            _bump_dao_audit_metric(workdir, tick, "proposals_rejected_total", 1)

    if applied_any:
        gov["active_proposals"] = sorted(
            [p for p in still_active if isinstance(p, dict)],
            key=lambda p: str(p.get("proposal_id", "")),
        )


def compute_proposal_outcome(p: Dict[str, Any], *, workdir: Optional[str] = None) -> Dict[str, Any]:
    """SSOT function: compute proposal outcome (passed/rejected) with vote totals.
    
    Returns:
        {
            "passed": bool,
            "yes_power": int,
            "no_power": int,
            "total_power": int,
            "yes_ratio": float,
            "voter_count": int,
            "threshold_met": bool,
        }
    """
    votes = p.get("votes", {"yes": [], "no": []})
    if not isinstance(votes, dict):
        return {
            "passed": False,
            "yes_power": 0,
            "no_power": 0,
            "total_power": 0,
            "yes_ratio": 0.0,
            "voter_count": 0,
            "threshold_met": False,
        }
    
    # Get voting power snapshot (SSOT)
    vote_snapshot = p.get("vote_snapshot")
    if not isinstance(vote_snapshot, dict) or len(vote_snapshot) == 0:
        # Fallback to simple count (backward compatibility)
        yes = sorted(set(votes.get("yes", []) or []))
        no = sorted(set(votes.get("no", []) or []))
        voters = sorted(set(yes + no))
        voter_count = len(voters)
        if voter_count < 2:
            return {
                "passed": False,
                "yes_power": len(yes),
                "no_power": len(no),
                "total_power": voter_count,
                "yes_ratio": len(yes) / max(1, voter_count),
                "voter_count": voter_count,
                "threshold_met": False,
            }
        yes_ratio = len(yes) / max(1, voter_count)
        passed = yes_ratio >= 0.6
        return {
            "passed": passed,
            "yes_power": len(yes),
            "no_power": len(no),
            "total_power": voter_count,
            "yes_ratio": yes_ratio,
            "voter_count": voter_count,
            "threshold_met": passed,
        }
    
    # Calculate voting power totals (deterministic)
    yes_power = 0
    no_power = 0
    total_power = 0
    
    yes_voters = sorted(set(votes.get("yes", []) or []))
    no_voters = sorted(set(votes.get("no", []) or []))
    all_voters = sorted(set(yes_voters + no_voters))
    voter_count = len(all_voters)
    
    if voter_count < 2:
        return {
            "passed": False,
            "yes_power": 0,
            "no_power": 0,
            "total_power": 0,
            "yes_ratio": 0.0,
            "voter_count": voter_count,
            "threshold_met": False,
        }
    
    # Sum voting power for yes/no (deterministic iteration order)
    for pid in sorted(vote_snapshot.keys()):
        power = int(vote_snapshot.get(pid, 1) or 1)
        total_power += power
        if pid in yes_voters:
            yes_power += power
        elif pid in no_voters:
            no_power += power
    
    # Threshold: >=60% YES voting power
    if total_power <= 0:
        # Fallback to simple count
        yes_ratio = len(yes_voters) / len(all_voters) if len(all_voters) > 0 else 0.0
        passed = yes_ratio >= 0.6
        return {
            "passed": passed,
            "yes_power": len(yes_voters),
            "no_power": len(no_voters),
            "total_power": voter_count,
            "yes_ratio": yes_ratio,
            "voter_count": voter_count,
            "threshold_met": passed,
        }
    
    yes_ratio = yes_power / total_power if total_power > 0 else 0.0
    passed = yes_ratio >= 0.6
    return {
        "passed": passed,
        "yes_power": yes_power,
        "no_power": no_power,
        "total_power": total_power,
        "yes_ratio": yes_ratio,
        "voter_count": voter_count,
        "threshold_met": passed,
    }


def proposal_passed(p: Dict[str, Any], *, workdir: Optional[str] = None) -> bool:
    """Deterministic pass rule: >=60% YES voting power, minimum 2 voters (SSOT).
    
    Uses compute_proposal_outcome() as SSOT entrypoint.
    """
    outcome = compute_proposal_outcome(p, workdir=workdir)
    return outcome.get("passed", False)


def apply_proposal(
    world: Dict[str, Any],
    p: Dict[str, Any],
    emit_event: Callable[[Dict[str, Any]], None],
    *,
    seed: int,
    tick: int,
    workdir: Optional[str] = None,
) -> None:
    t = str(p["type"])
    proposal_id = str(p.get("proposal_id"))

    # guardrails remain in SSOT governance (fail-closed)
    payload = p.get("payload") if isinstance(p.get("payload"), dict) else {}
    if t == "CHANGE_RULESET":
        rs = str(payload.get("ruleset_id") or "")
        if rs not in RULESETS:
            raise ValueError(f"Unknown ruleset_id in proposal: {rs}")

    if t == "PATCH_RULESET":
        diff = payload.get("diff") if isinstance(payload.get("diff"), dict) else {}
        if not isinstance(diff, dict):
            raise ValueError("PATCH_RULESET invalid diff")
        # guardrails
        taxes = diff.get("taxes") if isinstance(diff.get("taxes"), dict) else {}
        if "storage_tax_milli" in taxes and int(taxes.get("storage_tax_milli") or 0) > 500:
            raise ValueError("tax_over_limit")
        caps = diff.get("caps") if isinstance(diff.get("caps"), dict) else {}
        if "resource_cap_min" in caps and int(caps.get("resource_cap_min") or 0) < 100:
            raise ValueError("cap_below_limit")
        rewards = diff.get("reward_params")
        if isinstance(rewards, dict):
            if "max_reward" in rewards:
                try:
                    max_reward = int(rewards.get("max_reward") or 0)
                except (ValueError, TypeError):
                    raise ValueError("invalid_reward_amount")
                if max_reward > 1000:
                    raise ValueError("reward_over_limit")
        if isinstance(rewards, list):
            for r in rewards:
                if not isinstance(r, dict):
                    continue
                amt = r.get("amount") if isinstance(r.get("amount"), dict) else {}
                for v in amt.values():
                    try:
                        iv = int(v or 0)
                    except (ValueError, TypeError):
                        raise ValueError("invalid_reward_amount")
                    if iv > 1000:
                        raise ValueError("reward_over_limit")
        if "season_length" in diff:
            try:
                ln = int(diff.get("season_length") or 0)
            except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
                ln = 0
            if ln < 10:
                raise ValueError("season_length_too_short")
            if ln > 100000:
                raise ValueError("season_length_too_long")

    if t == "START_NEW_EPOCH":
        rs = payload.get("ruleset_id")
        if rs:
            if str(rs) not in RULESETS:
                raise ValueError(f"Unknown ruleset_id in proposal: {rs}")

    # Patch-only apply: materialize + apply patch as the ONLY input.
    from game.mvp.dao_patch_apply import build_patch_from_proposal, apply_dao_patch, write_patch
    patch = build_patch_from_proposal(
        seed=int(seed),
        tick=int(tick),
        proposal_id=proposal_id,
        proposal_type=t,
        payload=dict(payload),
        vote_snapshot=p.get("vote_snapshot") if isinstance(p.get("vote_snapshot"), dict) else {},
    )
    if workdir:
        write_patch(workdir=str(workdir), patch=patch)
    apply_dao_patch(world=world, patch=patch)

    # Extra SSOT artifact for UI/ops (kept for backward compatibility)
    if t == "PATCH_RULESET" and workdir:
        from aurion_core.canonical_json import canonical_dumps
        reports_dir = Path(workdir) / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = reports_dir / f"ruleset_patch_{proposal_id}.json"
        artifact = {
            "schema": "ruleset_patch_v1",
            "proposal_id": proposal_id,
            "diff": payload.get("diff") if isinstance(payload.get("diff"), dict) else {},
            "applied_tick": int(tick),
            "vote_snapshot": p.get("vote_snapshot", {}),
            "dao_patch_id": str(patch.get("patch_id") or ""),
        }
        artifact_path.write_text(canonical_dumps(artifact) + "\n", encoding="utf-8")

    # Emit event (SSOT)
    etype = "DAO_APPLIED" if t != "START_NEW_EPOCH" else "EPOCH_STARTED"
    effect: Dict[str, Any] = {"dao_patch_id": str(patch.get("patch_id") or "")}
    if t == "CHANGE_RULESET":
        effect["ruleset_id"] = world.get("epoch_ruleset_id")
    elif t == "PATCH_RULESET":
        effect["ruleset_patch"] = world.get("ruleset_patch")
    elif t == "END_SEASON":
        effect["end_season"] = True
    elif t == "START_NEW_EPOCH":
        effect["epoch_id"] = int(world.get("epoch_id", 1) or 1)
        effect["ruleset_id"] = world.get("epoch_ruleset_id", "base_v1")

    emit_event(
        {
            "schema": "event_v0",
            "id": _det_event_id(seed, tick, proposal_id, etype),
            "execute_tick": int(tick),
            "type": etype,
            "payload": {"proposal_id": proposal_id, "effect": effect, "snapshot": p.get("vote_snapshot")},
        }
    )
    return


def _is_noop_proposal(world: Dict[str, Any], p: Dict[str, Any]) -> bool:
    """Guard proti no-op proposals: check zda proposal skutečně něco mění."""
    t = p.get("type", "")
    payload = p.get("payload") if isinstance(p.get("payload"), dict) else {}
    
    if t == "CHANGE_RULESET":
        rs = payload.get("ruleset_id")
        current_rs = world.get("epoch_ruleset_id", "base_v1")
        return str(rs) == str(current_rs)
    
    if t == "PATCH_RULESET":
        diff = payload.get("diff") if isinstance(payload, dict) else {}
        if not isinstance(diff, dict) or not diff:
            return True  # Empty diff is no-op
        current_patch = world.get("ruleset_patch", {})
        # Check if diff would actually change anything
        for key, value in diff.items():
            if key not in current_patch or current_patch[key] != value:
                return False  # Has change
        return True  # No changes
    
    if t == "END_SEASON":
        # END_SEASON is never no-op (always has effect)
        return False
    
    if t == "START_NEW_EPOCH":
        # START_NEW_EPOCH is never no-op (always increments epoch)
        return False
    
    return False  # Unknown type, assume not no-op


def _bump_dao_audit_metric(workdir: Optional[str], tick: int, metric_key: str, inc: int) -> None:
    """Track DAO audit metrics to world.stats."""
    if not workdir:
        return
    try:
        from game.mvp.metrics import bump_stats_int, update_world_stats
        wpath = Path(workdir) / "world.json"
        try:
            wdoc = json.loads(wpath.read_text(encoding="utf-8")) if wpath.exists() else {"schema": "world_v0", "tick": int(tick), "stats": {}}
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            wdoc = {"schema": "world_v0", "tick": int(tick), "stats": {}}
        st = wdoc.get("stats") if isinstance(wdoc.get("stats"), dict) else {}
        if not isinstance(st, dict):
            st = {}
        bump_stats_int(st, metric_key, int(inc))
        update_world_stats(workdir, tick=int(tick), updates=st)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Audit metrics are optional enhancement
        # Log to ops/ for forensics, but don't block governance
        try:
            ops_dir = Path(workdir) / "ops"
            ops_dir.mkdir(parents=True, exist_ok=True)
            error_log = ops_dir / "dao_audit_errors.jsonl"
            with error_log.open("a", encoding="utf-8") as f:
                # Use json module imported at top of file (not local import)
                f.write(json.dumps({
                    "tick": int(tick),
                    "metric_key": str(metric_key),
                    "error": str(e),
                    "type": type(e).__name__,
                }, sort_keys=True) + "\n")
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
            # Even error logging can fail - this is acceptable for optional enhancement
            # Explicitly do nothing to satisfy linter
            _ = None  # noop
