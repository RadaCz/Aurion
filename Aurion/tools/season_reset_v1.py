from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps, canonical_hash


def _read_json(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not path.exists():
        return dict(default)
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return dict(default)
    return obj if isinstance(obj, dict) else dict(default)


def _write_json(path: Path, doc: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")


def _apply_research_season_policy_ssot(wd: Path, season_id: int) -> None:
    """Apply research season policy: reset active research, carry over branches (SSOT + proof)."""
    from pathlib import Path
    import json
    from aurion_core.canonical_json import canonical_dumps, canonical_hash
    
    # Load policy from SSOT
    repo_root = wd
    for _ in range(5):
        policy_path = repo_root / "game" / "config" / "research_modifiers_ssot.json"
        if policy_path.exists():
            break
        repo_root = repo_root.parent
    
    policy = {}
    if policy_path.exists():
        try:
            policy = json.loads(policy_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
            pass
    
    season_policy = policy.get("season_policy", {}) if isinstance(policy, dict) else {}
    reset_list = season_policy.get("reset_on_season_end", []) if isinstance(season_policy, dict) else []
    carry_over_list = season_policy.get("carry_over_on_season_end", []) if isinstance(season_policy, dict) else []
    
    # Load research.json (SSOT)
    research_path = wd / "research.json"
    if not research_path.exists():
        return
    
    try:
        research_doc = json.loads(research_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        return
    
    items = research_doc.get("items") if isinstance(research_doc, dict) else {}
    if not isinstance(items, dict):
        return
    
    # Apply policy per player (deterministic)
    changed = False
    for pid in sorted(items.keys()):
        player_research = items.get(pid)
        if not isinstance(player_research, dict):
            continue
        
        # Reset active research and progress
        if "active_research" in reset_list or "research_progress" in reset_list:
            if "active" in player_research:
                player_research["active"] = None
                changed = True
            if "progress" in player_research:
                player_research["progress"] = {}
                changed = True
        
        # Carry over branches (already in research.json, preserved)
        if "branches" not in player_research:
            player_research["branches"] = {}
    
    if changed:
        research_path.write_text(canonical_dumps(research_doc) + "\n", encoding="utf-8")
        
        # Write proof (SSOT)
        proof = {
            "schema": "research_season_policy_proof_v1",
            "season_id": int(season_id),
            "reset_fields": reset_list,
            "carry_over_fields": carry_over_list,
            "research_hash": canonical_hash(research_doc),
            "applied_tick": 0,  # Season reset happens at tick 0
        }
        proof_path = wd / "ops" / "research_season_policy_proof.json"
        proof_path.write_text(canonical_dumps(proof) + "\n", encoding="utf-8")


def _archive_files(*, wd: Path, season_id: int, files: List[str]) -> str:
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    arc = ops / "archive" / f"season_{int(season_id):04d}"
    arc.mkdir(parents=True, exist_ok=True)
    copied: List[str] = []
    for rel in files:
        src = wd / rel
        if not src.exists():
            continue
        dst = arc / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())
        copied.append(rel)
    rep = {"ok": True, "season_id": int(season_id), "copied": copied, "archive_dir": str(arc)}
    _write_json(ops / "season_archive_report.json", rep)
    return str(arc)


def reset_season(*, workdir: str, reason: str) -> Dict[str, Any]:
    """Deterministic reset ritual with memory.

    Behavior:
      - requires world.frozen=True (fail-closed)
      - archives truth + ops artifacts into ops/archive/season_XXXX/
      - clears volatile world state (markets, battles, scan journals)
      - bumps season_id by +1 and resets tick to 0
      - applies DAO enactments ONLY at this boundary for the new season_id
      - records carry_over application proof (SSOT)
    """
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)

    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)

    world = _read_json(wd / "world.json", {"schema": "world_v0", "tick": 0, "params": {}, "season": {}})
    if not bool(world.get("frozen")):
        rep = {"ok": False, "code": "world_not_frozen", "message": "world must be frozen before reset"}
        _write_json(ops / "season_reset_report.json", rep)
        return rep

    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    season_id = int(params.get("season_id") or 0)
    season_id_next = int(season_id) + 1

    archive_dir = _archive_files(
        wd=wd,
        season_id=season_id,
        files=[
            "world.json",
            "players.json",
            "villages.json",
            "alliances.json",
            "audit.json",
            "items.json",
            "market.json",
            "item_market.json",
            "dao_approved.json",
            "dao_pending_enactments.json",
            "dao_enacted.json",
            "ops/season_end_report.json",
            "ops/hall_of_fame.json",
            "ops/season_trigger_report.json",
            "ops/world_v1_report.json",
            "ops/carry_over_snapshot.json",
            "ops/carry_over_proof.json",
        ],
    )

    # Clear volatile docs
    if (wd / "market.json").exists():
        _write_json(wd / "market.json", {"schema": "market_v0", "offers": {}, "locks": {}, "journal": []})
    if (wd / "item_market.json").exists():
        _write_json(wd / "item_market.json", {"schema": "item_market_v0", "offers": {}, "journal": []})

    # Clear per-player scan journal but keep seen/scanned sets + meta.
    players = _read_json(wd / "players.json", {"schema": "players_v0", "players": {}})
    pmap = players.get("players") if isinstance(players.get("players"), dict) else {}
    for pid, p in sorted(pmap.items(), key=lambda it: str(it[0])):
        if not isinstance(p, dict):
            continue
        if "scan_journal" in p:
            p["scan_journal"] = []
    players["players"] = pmap
    _write_json(wd / "players.json", players)
    
    # Apply research season policy (SSOT + proof)
    _apply_research_season_policy_ssot(wd, season_id=int(season_id))

    # Reset world tick + unfreeze and advance season_id.
    world["tick"] = 0
    world["frozen"] = False
    if isinstance(params, dict):
        params.pop("season_end_reason", None)
        params.pop("season_end_tick", None)
    world["params"] = params

    # SSOT: reset per-season world.stats counters.
    try:
        from game.mvp.metrics import reset_per_season_stats
        st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        if not isinstance(st, dict):
            st = {}
        world["stats"] = reset_per_season_stats(st)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("SEASON_RESET_STATS_FAILED") from e

    _write_json(wd / "world.json", world)

    # Apply DAO enactments ONLY now (season boundary SSOT).
    from game.mvp.dao_enactments import apply_pending_enactments_for_season

    enact_rep = apply_pending_enactments_for_season(workdir=str(wd), season_id=int(season_id_next))
    _write_json(ops / "dao_enactment_report.json", enact_rep)

    # Carry-over application proof (SSOT)
    carry = _read_json(ops / "carry_over_snapshot.json", {"schema": "carry_over_v1", "season_id": int(season_id), "players": {}})
    carry_hash = canonical_hash(carry)
    _write_json(
        ops / "carry_over_applied.json",
        {
            "schema": "carry_over_applied_v1",
            "from_season_id": int(season_id),
            "to_season_id": int(season_id_next),
            "carry_hash": carry_hash,
        },
    )

    rep = {
        "ok": True,
        "season_id": int(season_id),
        "season_id_next": int(season_id_next),
        "archive_dir": archive_dir,
        "reason": str(reason),
        "reset": {"tick": 0, "frozen": False},
        "dao_enactment": enact_rep,
        "carry_over_applied": {"carry_hash": carry_hash},
    }
    _write_json(ops / "season_reset_report.json", rep)
    return rep


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--reason", default="manual")
    ns = ap.parse_args(argv)
    rep = reset_season(workdir=str(ns.workdir), reason=str(ns.reason))
    return 0 if rep.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
