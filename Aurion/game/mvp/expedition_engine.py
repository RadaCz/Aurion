from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional


# Deterministic 2-step "Expedition" encounter engine (Travian side activity).
#
# Server-side "dice" is hash-based (audit-friendly): no random().
# UI may animate dice, but the result comes from server.
#
# Loads expedition content from game/content/expeditions/*.json via expedition_content_loader.
# Legacy hardcoded SCENES removed - all content must come from SSOT (expedition_content_loader).


def _sha_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _d20_roll(*, player_id: str, run_id: str, step_id: str, choice: str, tick: int, epoch_id: int) -> int:
    # 1..20 inclusive
    h = _sha_hex(f"d20|{player_id}|{run_id}|{step_id}|{choice}|{tick}|{epoch_id}")
    return (int(h[:8], 16) % 20) + 1


def select_scene(*, player_id: str, epoch_id: int, tick: int, mission_id: str, repo_root: Optional[Path] = None) -> Dict[str, Any]:
    """Select scene for expedition. Uses content loader (SSOT). Fail-closed: raises if content not found."""
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    
    # Load expedition template from content (SSOT)
    from .expedition_content_loader import load_expedition_template, load_expedition_index
    
    # First try: load from expedition templates
    template = load_expedition_template(mission_id, repo_root)
    if template and isinstance(template, dict):
        # Use first step from template as the scene
        steps = template.get("steps", [])
        if isinstance(steps, list) and len(steps) > 0:
            first_step = steps[0]
            if isinstance(first_step, dict):
                choices = first_step.get("choices", [])
                if isinstance(choices, list) and len(choices) >= 2:
                    # Convert template step to scene format
                    options: Dict[str, str] = {}
                    choice_labels = ["A", "B", "C"]
                    for i, choice in enumerate(choices[:3]):
                        if isinstance(choice, dict):
                            label = str(choice.get("label", choice_labels[i]))
                            options[choice_labels[i]] = label
                    
                    return {
                        "scene_id": str(first_step.get("id", mission_id)),
                        "title": str(template.get("key", mission_id)),
                        "text": str(first_step.get("text", "")),
                        "options": options,
                        "template": template,  # Store full template for resolve
                    }
    
    # Second try: load from expedition_scenes_v1.json
    scenes_path = repo_root / "game" / "content" / "expedition_scenes_v1.json"
    if scenes_path.exists():
        try:
            import json
            scenes_doc = json.loads(scenes_path.read_text(encoding="utf-8"))
            scenes = scenes_doc.get("scenes", [])
            if isinstance(scenes, list) and len(scenes) > 0:
                # Deterministic selection based on mission_id
                h = _sha_hex(f"scene|{mission_id}|{player_id}|{epoch_id}|{tick}")
                idx = int(h[:8], 16) % len(scenes)
                scene = scenes[idx]
                if isinstance(scene, dict):
                    # Convert scene format to expected format
                    choices = scene.get("choices", [])
                    options: Dict[str, str] = {}
                    choice_labels = ["A", "B", "C"]
                    for i, choice in enumerate(choices[:3]):
                        if isinstance(choice, dict):
                            label = str(choice.get("label", choice_labels[i]))
                            options[choice_labels[i]] = label
                    
                    return {
                        "scene_id": str(scene.get("id", f"scene_{idx}")),
                        "title": str(scene.get("title", mission_id)),
                        "text": str(scene.get("text", "")),
                        "options": options,
                    }
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
            raise AssertionError("EXPEDITION_ENGINE_LOAD_FAILED") from e
    
    # Fail-closed: no content found
    raise ValueError(f"Expedition content not found for mission_id={mission_id}. Check game/content/expeditions/ or game/content/expedition_scenes_v1.json")


def start_run(*, player_id: str, epoch_id: int, tick: int, run_id: str, mission_id: str, repo_root: Optional[Path] = None) -> Dict[str, Any]:
    """Start an expedition run. Loads content from expedition_content_loader if available."""
    scene = select_scene(player_id=player_id, epoch_id=epoch_id, tick=tick, mission_id=mission_id, repo_root=repo_root)
    result = {
        "run_id": run_id,
        "player_id": player_id,
        "epoch_id": int(epoch_id),
        "start_tick": int(tick),
        "mission_id": str(mission_id),
        "scene_id": scene.get("scene_id", mission_id),
        "title": scene.get("title", mission_id),
        "text": scene.get("text", ""),
        "options": dict(scene.get("options", {})),
        "status": "STARTED",
    }
    # Store template if loaded from content
    if "template" in scene:
        result["template"] = scene["template"]
    return result


def resolve_run(run: Dict[str, Any], *, choice: str, tick: int, stat_mod: int = 0, loot_mult: float = 1.0, workdir: Optional[str] = None, repo_root: Optional[Path] = None) -> Dict[str, Any]:
    """Resolve an expedition run. Uses content loader if template is available."""
    choice = str(choice).upper().strip()
    if choice not in ("A", "B", "C"):
        raise ValueError("invalid_choice")

    player_id = str(run.get("player_id") or "")
    epoch_id = int(run.get("epoch_id") or 1)
    run_id = str(run.get("run_id") or "")
    scene_id = str(run.get("scene_id") or "")
    mission_id = str(run.get("mission_id") or "")
    
    # Try to use template from content loader
    template = run.get("template")
    if not template and repo_root:
        try:
            from .expedition_content_loader import load_expedition_template
            template = load_expedition_template(mission_id, repo_root)
        except (OSError, ValueError, TypeError, KeyError, ImportError):
            template = None

    roll = _d20_roll(player_id=player_id, run_id=run_id, step_id=scene_id, choice=choice, tick=int(tick), epoch_id=int(epoch_id))
    total = int(roll) + int(stat_mod)

    # Outcome bands (DnD vibe) - DC-based if template has DC, otherwise use bands
    band = "EPIC_FAIL"
    if template and isinstance(template, dict):
        # Use DC from template choice if available
        steps = template.get("steps", [])
        if isinstance(steps, list) and len(steps) > 0:
            first_step = steps[0]
            if isinstance(first_step, dict):
                choices = first_step.get("choices", [])
                choice_map = {"A": 0, "B": 1, "C": 2}
                choice_idx = choice_map.get(choice, 0)
                if choice_idx < len(choices):
                    choice_def = choices[choice_idx]
                    if isinstance(choice_def, dict):
                        dc = int(choice_def.get("dc", 10) or 10)
                        if total >= dc + 3:
                            band = "EPIC_SUCCESS"
                        elif total >= dc:
                            band = "SUCCESS"
                        elif total >= dc - 3:
                            band = "FAIL"
                        else:
                            band = "EPIC_FAIL"
    
    # Fallback to old band logic if no template
    if not template:
        if total <= 5:
            band = "EPIC_FAIL"
        elif total <= 9:
            band = "FAIL"
        elif total <= 14:
            band = "SUCCESS"
        else:
            band = "EPIC_SUCCESS"

    # Load loot/rewards from template if available, otherwise use hardcoded
    loot: Dict[str, int] = {"wood": 0, "clay": 0, "iron": 0, "food": 0}
    items: Dict[str, int] = {}
    
    if template and isinstance(template, dict):
        # Use rewards from template
        rewards = template.get("rewards", {})
        outcome_key = "success" if band in ("SUCCESS", "EPIC_SUCCESS") else "fail"
        outcome_rewards = rewards.get(outcome_key, {})
        
        if isinstance(outcome_rewards, dict):
            # Load loot
            template_loot = outcome_rewards.get("loot", {})
            if isinstance(template_loot, dict):
                loot.update({k: int(v or 0) for k, v in template_loot.items() if k in ("wood", "clay", "iron", "food")})
            
            # Load drops (weighted table)
            drops = outcome_rewards.get("drops", [])
            if isinstance(drops, list) and len(drops) > 0:
                # Pick weighted drop (deterministic)
                seed_str = f"drop|{player_id}|{run_id}|{choice}|{tick}|{epoch_id}"
                seed_hash = _sha_hex(seed_str)
                seed_int = int(seed_hash[:8], 16)
                total_weight = sum(int(d.get("weight", 0) or 0) for d in drops if isinstance(d, dict))
                if total_weight > 0:
                    pick = seed_int % total_weight
                    cumsum = 0
                    for drop in drops:
                        if not isinstance(drop, dict):
                            continue
                        weight = int(drop.get("weight", 0) or 0)
                        cumsum += weight
                        if pick < cumsum:
                            drop_items = drop.get("items", {})
                            if isinstance(drop_items, dict):
                                items.update({k: int(v or 0) for k, v in drop_items.items()})
                            break
            
            # Load key drop table if specified
            key_drop_table = outcome_rewards.get("key_drop_table")
            if key_drop_table and band in ("SUCCESS", "EPIC_SUCCESS") and repo_root:
                try:
                    import json
                    key_drops_path = repo_root / "game" / "content" / "faucets" / "dungeon_key_drops_v1.json"
                    if key_drops_path.exists():
                        key_drops_doc = json.loads(key_drops_path.read_text(encoding="utf-8"))
                        if isinstance(key_drops_doc, dict):
                            drops_dict = key_drops_doc.get("drops", {})
                            drops_list = drops_dict.get(str(key_drop_table), [])
                            if isinstance(drops_list, list) and len(drops_list) > 0:
                                # Pick weighted key drop (deterministic)
                                key_seed_str = f"key|{player_id}|{run_id}|{tick}|{epoch_id}"
                                key_seed_hash = _sha_hex(key_seed_str)
                                key_seed_int = int(key_seed_hash[:8], 16)
                                key_total_weight = sum(int(d.get("weight", 0) or 0) for d in drops_list if isinstance(d, dict))
                                if key_total_weight > 0:
                                    key_pick = key_seed_int % key_total_weight
                                    key_cumsum = 0
                                    for key_drop in drops_list:
                                        if not isinstance(key_drop, dict):
                                            continue
                                        key_weight = int(key_drop.get("weight", 0) or 0)
                                        key_cumsum += key_weight
                                        if key_pick < key_cumsum:
                                            key_item_id = key_drop.get("item_id")
                                            if key_item_id:
                                                items[str(key_item_id)] = items.get(str(key_item_id), 0) + 1
                                            break
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
                    raise AssertionError("EXPEDITION_ENGINE_OUTCOME_APPLY_FAILED") from e
    
    # Fallback to hardcoded loot if no template
    if not template:
        if band in ("SUCCESS", "EPIC_SUCCESS"):
            if choice == "A":
                loot["wood"] = 6
            elif choice == "B":
                loot["clay"] = 6
            else:
                loot["iron"] = 5
            loot["food"] = 3
            if band == "EPIC_SUCCESS":
                loot["food"] += 2
                for k in ("wood", "clay", "iron"):
                    if loot[k] > 0:
                        loot[k] += 2
        elif band == "FAIL":
            loot["food"] = 1
        
        # Hardcoded item drops
        if band in ("SUCCESS", "EPIC_SUCCESS"):
            items["book/basic"] = 1
        if band == "EPIC_SUCCESS":
            items["key/dungeon_t1"] = 1
            bp_key = _sha_hex(f"bp|{scene_id}|{choice}")[:8]
            items[f"bp/weapon_{bp_key}_t1"] = 1
    
    # Apply research identity loot multiplier
    if float(loot_mult) != 1.0:
        for k in ("wood", "clay", "iron", "food"):
            if loot.get(k, 0) > 0:
                loot[k] = max(1, int(round(int(loot[k]) * float(loot_mult))))

    # Risk/penalty model: consistent injury/lock/cost across nodes
    injury = 0
    lock_ticks = 0
    cost: Dict[str, int] = {}
    
    # Apply penalties based on band and choice risk
    if template and isinstance(template, dict):
        steps = template.get("steps", [])
        if isinstance(steps, list) and len(steps) > 0:
            first_step = steps[0]
            if isinstance(first_step, dict):
                choices = first_step.get("choices", [])
                choice_map = {"A": 0, "B": 1, "C": 2}
                choice_idx = choice_map.get(choice, 0)
                if choice_idx < len(choices):
                    choice_def = choices[choice_idx]
                    if isinstance(choice_def, dict):
                        # Load risk/penalty from choice definition
                        risk = choice_def.get("risk", {})
                        if isinstance(risk, dict):
                            injury = int(risk.get("injury", 0) or 0)
                            lock_ticks = int(risk.get("lock_ticks", 0) or 0)
                            cost = risk.get("cost", {})
                            if not isinstance(cost, dict):
                                cost = {}
    
    # Apply band-based penalties (fail = more penalty)
    if band == "EPIC_FAIL":
        injury = max(injury, 2)  # Minimum injury on epic fail
        lock_ticks = max(lock_ticks, 5)  # Minimum lock on epic fail
    elif band == "FAIL":
        injury = max(injury, 1)  # Minimum injury on fail
        lock_ticks = max(lock_ticks, 2)  # Minimum lock on fail
    
    outcome = "LOOT" if any(int(loot.get(k, 0) or 0) > 0 for k in ("wood", "clay", "iron", "food")) else "SETBACK"
    if injury > 0 or lock_ticks > 0:
        outcome = "INJURY" if injury > 0 else "SETBACK"

    opt_text = (run.get("options") or {}).get(choice) or choice
    text = f"{run.get('title', mission_id)}: You chose '{opt_text}'. Roll={roll} (+{stat_mod}) -> {band}."
    if outcome == "LOOT":
        text += f" Loot: {loot}."
    if injury > 0:
        text += f" Injury: {injury}."
    if lock_ticks > 0:
        text += f" Locked for {lock_ticks} ticks."

    return {
        "run_id": run_id,
        "scene_id": scene_id,
        "mission_id": mission_id,
        "choice": choice,
        "roll": int(roll),
        "stat_mod": int(stat_mod),
        "total": int(total),
        "band": band,
        "outcome": outcome,
        "loot": loot,
        "items": items,
        "injury": int(injury),
        "lock_ticks": int(lock_ticks),
        "cost": dict(cost) if isinstance(cost, dict) else {},
        "text": text,
        "resolve_tick": int(tick),
    }
