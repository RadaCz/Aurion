from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps

from game.client_writer import write_command
from game.gear.gear_law import (
    hero_salvage_yield_token,
    hero_shard_recipe_required,
    load_gear_law_contract,
    validate_hero_rarity,
)
from game.mvp.tick_runner import init_workdir, run_tick
from game.world.map_generator import get_tile


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Deterministic HERO gear pacing report")
    p.add_argument("--work-root", required=True, help="Work root (writes reports/game_gear_economy_pacing_report.json)")
    p.add_argument("--seed", type=int, required=True, help="Deterministic seed")
    return p.parse_args()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def _write_json(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(obj), encoding="utf-8")


def _sha256_json(obj: Any) -> str:
    b = canonical_dumps(obj).encode("utf-8")
    return hashlib.sha256(b).hexdigest()


def _load_pacing_contract(*, repo_root: Path, override_path: Optional[Path]) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    """Fail-closed loader + minimal validation.

    Returns (contract_or_none, violations).
    """

    violations: List[Dict[str, Any]] = []
    p = override_path if override_path is not None else (repo_root / "game" / "contracts" / "game_gear_pacing_contract_v1.json")
    obj = _read_json(p)
    if not isinstance(obj, dict):
        violations.append({"code": "pacing_contract_missing_or_invalid", "path": str(p)})
        return None, violations

    if str(obj.get("schema") or "") != "game_gear_pacing_contract_v1":
        violations.append({"code": "pacing_contract_bad_schema", "schema": str(obj.get("schema") or "")})
        return None, violations

    window_ticks = obj.get("window_ticks")
    targets = obj.get("targets")
    if not isinstance(window_ticks, int) or int(window_ticks) <= 0:
        violations.append({"code": "pacing_contract_bad_window_ticks"})
        return None, violations
    if not isinstance(targets, dict):
        violations.append({"code": "pacing_contract_missing_targets"})
        return None, violations

    # Required scalar targets.
    req_int_keys = [
        "hero_dungeon_items_min",
        "hero_dungeon_items_max",
        "hero_salvages_min",
        "hero_salvages_max",
        "shard_recipe_crafts_min",
        "shard_recipe_crafts_max",
    ]
    for k in req_int_keys:
        v = targets.get(k)
        if not isinstance(v, int) or int(v) < 0:
            violations.append({"code": "pacing_contract_bad_target_int", "key": str(k)})
            return None, violations

    # Required rarity maps.
    rmin = targets.get("rarity_distribution_min")
    rmax = targets.get("rarity_distribution_max")
    if not isinstance(rmin, dict) or not isinstance(rmax, dict):
        violations.append({"code": "pacing_contract_missing_rarity_maps"})
        return None, violations

    law = load_gear_law_contract(repo_root=repo_root)
    rarities = law.get("hero_gear_rules", {}).get("rarity_order") if isinstance(law, dict) else None
    if not isinstance(rarities, list) or not all(isinstance(x, str) and x.strip() for x in rarities):
        violations.append({"code": "pacing_contract_cannot_read_gear_law_rarities"})
        return None, violations

    for r in rarities:
        a = rmin.get(r)
        b = rmax.get(r)
        if not isinstance(a, int) or int(a) < 0:
            violations.append({"code": "pacing_contract_bad_rarity_min", "rarity": str(r)})
            return None, violations
        if not isinstance(b, int) or int(b) < 0:
            violations.append({"code": "pacing_contract_bad_rarity_max", "rarity": str(r)})
            return None, violations
        if int(a) > int(b):
            violations.append({"code": "pacing_contract_rarity_min_gt_max", "rarity": str(r)})
            return None, violations

    return obj, violations


def _gate_between(*, value: int, vmin: int, vmax: int, code: str, field: str) -> List[Dict[str, Any]]:
    if int(value) < int(vmin):
        return [{"code": str(code), "field": str(field), "op": "min", "value": int(value), "min": int(vmin)}]
    if int(value) > int(vmax):
        return [{"code": str(code), "field": str(field), "op": "max", "value": int(value), "max": int(vmax)}]
    return []


def _read_player_village_id(*, wd: Path, player_id: str) -> Optional[str]:
    vdoc = _read_json(wd / "villages.json")
    villages = vdoc.get("villages") if isinstance(vdoc, dict) else None
    if not isinstance(villages, dict):
        return None
    for vid, v in sorted(villages.items(), key=lambda kv: str(kv[0])):
        if isinstance(v, dict) and str(v.get("owner_id") or "") == str(player_id):
            return str(vid)
    return None


def _read_player_hero_id(*, wd: Path, player_id: str) -> Optional[str]:
    hdoc = _read_json(wd / "heroes.json")
    items = hdoc.get("items") if isinstance(hdoc, dict) else None
    if not isinstance(items, list):
        return None
    for h in items:
        if isinstance(h, dict) and str(h.get("owner_id") or "") == str(player_id):
            hid = str(h.get("hero_id") or "").strip()
            if hid:
                return hid
    return None


def _force_troops_stock(*, wd: Path, village_id: str) -> None:
    """Test-only mutation to keep raid inputs stable for a bounded scenario.

    This is not used in runtime play; it's a deterministic harness for a report.
    """

    vdoc = _read_json(wd / "villages.json")
    if not isinstance(vdoc, dict):
        return
    villages = vdoc.get("villages")
    if not isinstance(villages, dict):
        return
    v = villages.get(village_id)
    if not isinstance(v, dict):
        return

    # Must stay within validate_villages troop cap (default total <= 5000).
    v = dict(v)
    v["troops"] = {"militia": 2500, "archer": 2500, "scout": 0}
    villages = dict(villages)
    villages[str(village_id)] = v
    vdoc = dict(vdoc)
    vdoc["villages"] = villages
    (wd / "villages.json").write_text(
        json.dumps(vdoc, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _find_dungeons(*, world_seed: str, max_count: int) -> List[Tuple[int, int]]:
    out: List[Tuple[int, int]] = []
    for x in range(-15, 16):
        for y in range(-15, 16):
            t = get_tile(x, y, world_seed)
            poi = t.get("poi") if isinstance(t, dict) else None
            if isinstance(poi, dict) and str(poi.get("type") or "") == "dungeon":
                out.append((int(x), int(y)))
                if len(out) >= int(max_count):
                    return out
    return out


def _equipment_drops(*, wd: Path, owner_id: str) -> List[Dict[str, Any]]:
    inv = _read_json(wd / "inventory.json")
    items = inv.get("items") if isinstance(inv, dict) else None
    if not isinstance(items, list):
        return []
    out: List[Dict[str, Any]] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        if str(it.get("type") or "") != "equipment":
            continue
        if str(it.get("owner_id") or "") != str(owner_id):
            continue
        src = it.get("source") if isinstance(it.get("source"), dict) else {}
        if str(src.get("kind") or "") != "dungeon_clear":
            continue
        out.append(it)
    return out


def export_game_gear_economy_pacing_report(
    *,
    repo_root: Path,
    work_root: Path,
    seed: int,
    pacing_contract_path: Optional[Path] = None,
) -> Path:
    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    # Internal deterministic sandbox.
    game_wd = work_root / ".aurion" / "tmp" / "gear_pacing_workdir_v1"
    if game_wd.exists():
        shutil.rmtree(game_wd)
    game_wd.mkdir(parents=True, exist_ok=True)

    contract_path = game_wd / "contract.json"
    contract_path.write_text(
        json.dumps(
            {"schema": "contract_v0", "world_seed": str(seed)},
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    # Enable dungeon loop (default is fail-closed OFF).
    (game_wd / "world_config.json").write_text(
        json.dumps(
            # squad_cap 100000 = explicit cap opt-out: the pacing scenario predates
            # the P10 cap and its subject is gear economy flow, not party size.
            {"schema": "world_config_v1", "dungeon": {"run_enabled": True, "squad_cap": 100000}},
            sort_keys=True,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    ok = True
    scenario_completed = False
    violations: List[Dict[str, Any]] = []

    pacing_contract, contract_violations = _load_pacing_contract(repo_root=repo_root, override_path=pacing_contract_path)
    if pacing_contract is None:
        ok = False
        violations.extend(contract_violations)

    player_id = "player1"

    dungeon_clears = 0
    gear_drops = 0
    salvage_ok = 0
    salvage_rejected = 0
    recipe_crafted = 0

    minted_shards_by_token: Dict[str, int] = {}
    burned_shards_by_token: Dict[str, int] = {}
    drop_rarity_counts: Dict[str, int] = {}

    # Run scenario.
    try:
        init_workdir(str(game_wd), seed=int(seed), season_length_ticks=120)

        # One player bootstrap.
        write_command(
            str(game_wd),
            player_id=player_id,
            command_type="REGISTER",
            payload={"nickname": "PacingPlayer", "village_name": "PacingVillage", "x": 5, "y": 5},
            client_request_id="pacing_reg",
        )
        run_tick(str(game_wd), contract_path=str(contract_path))

        vid = _read_player_village_id(wd=game_wd, player_id=player_id)
        if vid is None:
            ok = False
            violations.append({"code": "missing_village"})
        else:
            _force_troops_stock(wd=game_wd, village_id=vid)

        # Ensure the player has a HERO (salvage + recipe are hero-driven).
        hero_id = _read_player_hero_id(wd=game_wd, player_id=player_id)
        if hero_id is None:
            write_command(
                str(game_wd),
                player_id=player_id,
                command_type="HERO_CREATE",
                payload={"name": "PacingHero"},
                client_request_id="pacing_hero_create",
            )
            run_tick(str(game_wd), contract_path=str(contract_path))
            hero_id = _read_player_hero_id(wd=game_wd, player_id=player_id)
        if hero_id is None:
            ok = False
            violations.append({"code": "missing_hero"})

        # Deterministic dungeon selection.
        dungeons = _find_dungeons(world_seed=str(seed), max_count=3)
        if len(dungeons) == 0:
            ok = False
            violations.append({"code": "no_dungeons_found"})

        # Clear a few dungeons.
        for i, (dx, dy) in enumerate(dungeons, start=1):
            if not ok:
                break
            cleared_here = False

            # Bounded raid attempts.
            for step in range(1, 11):
                write_command(
                    str(game_wd),
                    player_id=player_id,
                    command_type="DUNGEON_RAID",
                    payload={
                        "x": int(dx),
                        "y": int(dy),
                        "troops": {"militia": 1000, "archer": 1000},
                        "choice": "hold",
                        "from_village_id": str(vid),
                    },
                    client_request_id=f"pacing_raid_{i}_{step}",
                )
                run_tick(str(game_wd), contract_path=str(contract_path))

                # Keep next input stable (combat consumes troops).
                _force_troops_stock(wd=game_wd, village_id=str(vid))

                runs_p = game_wd / "dungeon_runs.json"
                runs_doc = _read_json(runs_p) if runs_p.exists() else None
                runs = runs_doc.get("runs") if isinstance(runs_doc, dict) else None
                if isinstance(runs, dict):
                    for _rid, run in sorted(runs.items(), key=lambda kv: str(kv[0])):
                        if not isinstance(run, dict):
                            continue
                        if str(run.get("player_id") or "") != player_id:
                            continue
                        if int(run.get("x") or 0) != int(dx) or int(run.get("y") or 0) != int(dy):
                            continue
                        if str(run.get("status") or "") == "CLEARED":
                            cleared_here = True
                            break
                if cleared_here:
                    dungeon_clears += 1
                    break

            if not cleared_here:
                ok = False
                violations.append({"code": "dungeon_not_cleared", "x": int(dx), "y": int(dy)})

        # Read gear drops.
        if ok:
            drops = _equipment_drops(wd=game_wd, owner_id=player_id)
            gear_drops = int(len(drops))
            for it in drops:
                r = str(it.get("rarity") or "")
                if r:
                    drop_rarity_counts[r] = int(drop_rarity_counts.get(r, 0)) + 1

            if gear_drops == 0:
                ok = False
                violations.append({"code": "no_gear_drops"})

        # Salvage all drops.
        if ok and hero_id is not None:
            drops = _equipment_drops(wd=game_wd, owner_id=player_id)
            for it in sorted(drops, key=lambda x: str(x.get("item_id") or "")):
                iid = str(it.get("item_id") or "").strip()
                if not iid:
                    ok = False
                    violations.append({"code": "drop_missing_item_id"})
                    break
                write_command(
                    str(game_wd),
                    player_id=player_id,
                    command_type="SALVAGE_ITEM",
                    payload={"hero_id": str(hero_id), "item_id": str(iid)},
                    client_request_id=f"pacing_salvage_{iid}",
                )
                run_tick(str(game_wd), contract_path=str(contract_path))

        # Parse events for minted shard totals.
        events_p = game_wd / "events.jsonl"
        events: List[Dict[str, Any]] = []
        if events_p.exists():
            for line in events_p.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    ev = json.loads(line)
                except (json.JSONDecodeError, ValueError, TypeError):
                    continue
                if isinstance(ev, dict):
                    events.append(ev)

        for ev in events:
            et = str(ev.get("type") or "")
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            if et == "ITEM_SALVAGED":
                salvage_ok += 1
                token = str(payload.get("rarity_token") or "")
                qty = int(payload.get("rarity_shards") or 0)
                if token and qty > 0:
                    minted_shards_by_token[token] = int(minted_shards_by_token.get(token, 0)) + int(qty)
            elif et == "ITEM_SALVAGE_REJECTED":
                salvage_rejected += 1
            elif et == "HERO_SHARD_RECIPE_CRAFTED":
                recipe_crafted += 1
                burned = payload.get("burned") if isinstance(payload.get("burned"), dict) else {}
                token = str(burned.get("token") or "")
                qty = int(burned.get("qty") or 0)
                if token and qty > 0:
                    burned_shards_by_token[token] = int(burned_shards_by_token.get(token, 0)) + int(qty)

        # Attempt 1 recipe craft for the most common drop rarity (if we can afford it).
        if ok and hero_id is not None:
            law = load_gear_law_contract(repo_root=repo_root)

            # Determine candidate rarity.
            candidate_rarity = ""
            if drop_rarity_counts:
                best = sorted(drop_rarity_counts.items(), key=lambda kv: (-int(kv[1]), str(kv[0])))[0]
                candidate_rarity = str(best[0])

            if candidate_rarity and validate_hero_rarity(rarity=candidate_rarity, law=law):
                token = hero_salvage_yield_token(rarity=candidate_rarity, law=law)
                need = int(hero_shard_recipe_required(law=law, token=str(token) if token else None) or 0)

                hdoc = _read_json(game_wd / "heroes.json")
                items = hdoc.get("items") if isinstance(hdoc, dict) else None
                hero = None
                if isinstance(items, list):
                    for h in items:
                        if isinstance(h, dict) and str(h.get("hero_id") or "") == str(hero_id):
                            hero = h
                            break
                rarity_shards = hero.get("rarity_shards") if isinstance(hero, dict) else None
                have = int(rarity_shards.get(str(token), 0) or 0) if isinstance(rarity_shards, dict) and token else 0

                if token and need > 0 and have >= need:
                    write_command(
                        str(game_wd),
                        player_id=player_id,
                        command_type="CRAFT_HERO_GEAR_FROM_SHARDS",
                        payload={"hero_id": str(hero_id), "rarity": str(candidate_rarity)},
                        client_request_id="pacing_recipe_1",
                    )
                    run_tick(str(game_wd), contract_path=str(contract_path))

                    # Re-parse events deterministically (append-only).
                    events = []
                    if events_p.exists():
                        for line in events_p.read_text(encoding="utf-8").splitlines():
                            if not line.strip():
                                continue
                            try:
                                ev = json.loads(line)
                            except (json.JSONDecodeError, ValueError, TypeError):
                                continue
                            if isinstance(ev, dict):
                                events.append(ev)
                    recipe_crafted = 0
                    burned_shards_by_token = {}
                    for ev in events:
                        et = str(ev.get("type") or "")
                        payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
                        if et == "HERO_SHARD_RECIPE_CRAFTED":
                            recipe_crafted += 1
                            burned = payload.get("burned") if isinstance(payload.get("burned"), dict) else {}
                            t2 = str(burned.get("token") or "")
                            q2 = int(burned.get("qty") or 0)
                            if t2 and q2 > 0:
                                burned_shards_by_token[t2] = int(burned_shards_by_token.get(t2, 0)) + int(q2)

        # Scenario success criteria: we must have exercised the loop at least once.
        scenario_completed = bool(ok and dungeon_clears > 0 and gear_drops > 0 and salvage_ok > 0)
        if not scenario_completed:
            ok = False
            violations.append(
                {
                    "code": "scenario_incomplete",
                    "metrics": {
                        "dungeon_clears": int(dungeon_clears),
                        "gear_drops": int(gear_drops),
                        "salvage_ok": int(salvage_ok),
                    },
                }
            )

        # Contract-gated pacing thresholds (must be able to FAIL).
        if ok and scenario_completed and pacing_contract is not None:
            targets = pacing_contract.get("targets") if isinstance(pacing_contract, dict) else None
            if not isinstance(targets, dict):
                ok = False
                violations.append({"code": "pacing_contract_missing_targets_runtime"})
            else:
                violations.extend(
                    _gate_between(
                        value=int(gear_drops),
                        vmin=int(targets.get("hero_dungeon_items_min") or 0),
                        vmax=int(targets.get("hero_dungeon_items_max") or 0),
                        code="pacing_gate_out_of_range",
                        field="hero_dungeon_items",
                    )
                )
                violations.extend(
                    _gate_between(
                        value=int(salvage_ok),
                        vmin=int(targets.get("hero_salvages_min") or 0),
                        vmax=int(targets.get("hero_salvages_max") or 0),
                        code="pacing_gate_out_of_range",
                        field="hero_salvages",
                    )
                )
                violations.extend(
                    _gate_between(
                        value=int(recipe_crafted),
                        vmin=int(targets.get("shard_recipe_crafts_min") or 0),
                        vmax=int(targets.get("shard_recipe_crafts_max") or 0),
                        code="pacing_gate_out_of_range",
                        field="shard_recipe_crafts",
                    )
                )

                rmin = targets.get("rarity_distribution_min")
                rmax = targets.get("rarity_distribution_max")
                if not isinstance(rmin, dict) or not isinstance(rmax, dict):
                    ok = False
                    violations.append({"code": "pacing_contract_missing_rarity_maps_runtime"})
                else:
                    # Read allowed rarities from Gear Law (SSOT).
                    law = load_gear_law_contract(repo_root=repo_root)
                    rarities = law.get("hero_gear_rules", {}).get("rarity_order") if isinstance(law, dict) else None
                    if not isinstance(rarities, list):
                        ok = False
                        violations.append({"code": "pacing_gate_cannot_read_rarities"})
                    else:
                        for r in rarities:
                            observed = int(drop_rarity_counts.get(str(r), 0) or 0)
                            mn = rmin.get(str(r))
                            mx = rmax.get(str(r))
                            if isinstance(mn, int) and isinstance(mx, int):
                                violations.extend(
                                    _gate_between(
                                        value=observed,
                                        vmin=int(mn),
                                        vmax=int(mx),
                                        code="pacing_gate_rarity_out_of_range",
                                        field=f"drop_rarity_counts.{str(r)}",
                                    )
                                )
                            else:
                                ok = False
                                violations.append({"code": "pacing_contract_bad_rarity_bounds_runtime", "rarity": str(r)})

                if len(violations) > 0:
                    # If any gate violations exist, pacing is not OK.
                    ok = False

    except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError) as e:
        ok = False
        violations.append({"code": "collector_failed", "reason": str(e)})

    contract_hash = _sha256_json(pacing_contract) if isinstance(pacing_contract, dict) else ""

    report: Dict[str, Any] = {
        "schema": "game_gear_economy_pacing_report_v1",
        "ok": bool(ok),
        "scenario_completed": bool(scenario_completed),
        "seed": int(seed),
        "pacing_contract": {
            "schema": str(pacing_contract.get("schema")) if isinstance(pacing_contract, dict) else "",
            "sha256": str(contract_hash),
            "path": str(pacing_contract_path) if pacing_contract_path is not None else "game/contracts/game_gear_pacing_contract_v1.json",
            "window_ticks": int(pacing_contract.get("window_ticks")) if isinstance(pacing_contract, dict) and isinstance(pacing_contract.get("window_ticks"), int) else 0,
            "targets": pacing_contract.get("targets") if isinstance(pacing_contract, dict) and isinstance(pacing_contract.get("targets"), dict) else {},
        },
        "scenario": {
            "dungeons_target": 3,
            "raid_attempts_per_dungeon": 10,
        },
        "metrics": {
            "dungeon_clears": int(dungeon_clears),
            "gear_drops": int(gear_drops),
            "salvage_ok": int(salvage_ok),
            "salvage_rejected": int(salvage_rejected),
            "recipe_crafted": int(recipe_crafted),
            "minted_shards_by_token": dict(sorted(minted_shards_by_token.items(), key=lambda kv: str(kv[0]))),
            "burned_shards_by_token": dict(sorted(burned_shards_by_token.items(), key=lambda kv: str(kv[0]))),
            "drop_rarity_counts": dict(sorted(drop_rarity_counts.items(), key=lambda kv: str(kv[0]))),
        },
        "violations": list(violations),
        "generated_by": "tools/game_gear_economy_pacing_report.py",
    }

    out = reports_dir / "game_gear_economy_pacing_report.json"
    _write_json(out, report)
    return out


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(args.work_root).resolve()
    export_game_gear_economy_pacing_report(repo_root=repo_root, work_root=work_root, seed=int(args.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
