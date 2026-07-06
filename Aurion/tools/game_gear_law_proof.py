from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps

from game.gear.gear_law import (
    contract_sha256,
    load_game_law_registry,
    load_gear_law_contract,
    classify_item_key,
    validate_hero_rarity,
)


def _read_json(path: Path) -> Any:
    import json

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def export_game_gear_law_proof(*, repo_root: Path, work_root: Path) -> None:
    violations: List[Dict[str, Any]] = []
    ok = True

    try:
        reg = load_game_law_registry(repo_root=repo_root)
        law = load_gear_law_contract(repo_root=repo_root)
    except AssertionError as e:
        ok = False
        reg = {}
        law = {}
        violations.append({"code": "gear_law_load_failed", "reason": str(e)})

    sha = ""
    if ok:
        try:
            sha = contract_sha256(repo_root=repo_root)
        except (OSError, ValueError, TypeError):
            ok = False
            violations.append({"code": "contract_sha256_failed", "reason": "io_error"})

    squad_total = 0
    hero_total = 0
    craft_equipment_total = 0
    if ok:
        items_p = repo_root / "game" / "content" / "items" / "gear_v1.json"
        items_obj = _read_json(items_p)
        squad = items_obj.get("gear") if isinstance(items_obj, dict) else None
        if not isinstance(squad, dict):
            ok = False
            violations.append({"code": "squad_gear_missing", "reason": "gear missing"})
            squad = {}

        for k in sorted(squad.keys()):
            squad_total += 1
            cls = classify_item_key(key=str(k), repo_root=repo_root, law=law)
            if str(cls.get("item_class")) != "SQUAD_GEAR":
                ok = False
                violations.append({"code": "squad_key_not_classified_squad", "item_key": str(k)})
            if cls.get("tier") is None:
                ok = False
                violations.append({"code": "squad_key_missing_tier", "item_key": str(k)})

        gear_p = repo_root / "game" / "content" / "gear_v1.json"
        gear_obj = _read_json(gear_p)
        temps = gear_obj.get("gear_templates") if isinstance(gear_obj, dict) else None
        if not isinstance(temps, list):
            ok = False
            violations.append({"code": "hero_templates_missing", "reason": "gear_templates missing"})
            temps = []

        hero_ids: List[str] = []
        for it in temps:
            if isinstance(it, dict):
                tid = str(it.get("id") or "")
                if tid:
                    hero_ids.append(tid)

        for tid in sorted(hero_ids):
            hero_total += 1
            cls = classify_item_key(key=str(tid), repo_root=repo_root, law=law)
            if str(cls.get("item_class")) != "HERO_GEAR":
                ok = False
                violations.append({"code": "hero_template_not_classified_hero", "template_id": str(tid)})
            rarity = str(cls.get("rarity") or "")
            if not rarity or not validate_hero_rarity(rarity=rarity, law=law):
                ok = False
                violations.append({"code": "hero_template_bad_rarity", "template_id": str(tid), "rarity": rarity})

        inter = sorted(set([str(k) for k in squad.keys()]).intersection(set(hero_ids)))
        if len(inter) != 0:
            ok = False
            for k in inter:
                violations.append({"code": "gear_key_collision", "key": str(k)})

        # Token collision: rarity shard tokens must not collide with legacy tier-shard systems.
        # Source of truth for tier-shards is the crafting recipes "shards" dict (e.g. shard_t1).
        # This keeps HERO rarity shards un-mixable with T1/T2/T3 shard economies.
        hero_tokens = law.get("hero_shard_token_order") if isinstance(law, dict) else None
        if not isinstance(hero_tokens, list):
            ok = False
            violations.append({"code": "gear_law_contract_bad_hero_shard_token_order", "reason": "not_a_list"})
            hero_tokens = []
        hero_tokens_s = [str(x) for x in hero_tokens if isinstance(x, str) and str(x)]

        tier_shard_tokens: List[str] = []
        craft_p = repo_root / "game" / "content" / "crafting" / "recipes_v1.json"
        craft_obj = _read_json(craft_p)
        recipes = craft_obj.get("recipes") if isinstance(craft_obj, dict) else None
        if isinstance(recipes, dict):
            for rid in sorted(recipes.keys()):
                rec = recipes.get(rid)
                if not isinstance(rec, dict):
                    continue
                shards = rec.get("shards") if isinstance(rec.get("shards"), dict) else {}
                if isinstance(shards, dict):
                    for sk in sorted(shards.keys()):
                        if isinstance(sk, str) and sk:
                            tier_shard_tokens.append(str(sk))
        tier_set = set(tier_shard_tokens)
        for t in sorted(set(hero_tokens_s)):
            if t in tier_set:
                ok = False
                violations.append({
                    "code": "hero_shard_token_collides_with_tier_shards",
                    "token": str(t),
                    "source": "game/content/crafting/recipes_v1.json:recipes.*.shards",
                })

        
        # Contract sanity: salvage yield amount map must cover all hero rarities and be strictly positive ints.
        hero_rules = law.get("hero_gear_rules") if isinstance(law.get("hero_gear_rules"), dict) else {}
        rarity_order = hero_rules.get("rarity_order") if isinstance(hero_rules.get("rarity_order"), list) else []
        rarity_order_s = [str(x) for x in rarity_order if isinstance(x, str) and str(x)]
        amt_map = hero_rules.get("salvage_yield_amount_by_rarity") if isinstance(hero_rules.get("salvage_yield_amount_by_rarity"), dict) else None
        if not isinstance(amt_map, dict):
            ok = False
            violations.append({"code": "gear_law_contract_bad_salvage_yield_amount_map", "reason": "not_a_dict"})
            amt_map = {}
        for r in sorted(set(rarity_order_s)):
            if r not in amt_map:
                ok = False
                violations.append({"code": "gear_law_contract_missing_salvage_yield_amount_for_rarity", "rarity": str(r)})
                continue
            v = amt_map.get(r)
            if not isinstance(v, int) or int(v) <= 0:
                ok = False
                violations.append({"code": "gear_law_contract_bad_salvage_yield_amount_value", "rarity": str(r), "value": v})

        # Contract sanity: shard recipe requirement map must cover all hero shard tokens and be strictly positive ints.
        shard_recipe = law.get("shard_recipe") if isinstance(law.get("shard_recipe"), dict) else {}
        need_map = shard_recipe.get("shards_required_by_token") if isinstance(shard_recipe.get("shards_required_by_token"), dict) else None
        if not isinstance(need_map, dict):
            ok = False
            violations.append({"code": "gear_law_contract_bad_shards_required_by_token", "reason": "not_a_dict"})
            need_map = {}
        for tok in sorted(set(hero_tokens_s)):
            if tok not in need_map:
                ok = False
                violations.append({"code": "gear_law_contract_missing_shards_required_for_token", "token": str(tok)})
                continue
            nv = need_map.get(tok)
            if not isinstance(nv, int) or int(nv) <= 0:
                ok = False
                violations.append({"code": "gear_law_contract_bad_shards_required_value", "token": str(tok), "value": nv})

# Craft-output sanity: any crafting recipe that outputs equipment must output SQUAD_GEAR.
        # This prevents accidental blueprint crafting of HERO_GEAR and keeps Gear Law as SSOT.
        craft_p = repo_root / "game" / "content" / "crafting" / "recipes_v1.json"
        craft_obj = _read_json(craft_p)
        recipes = craft_obj.get("recipes") if isinstance(craft_obj, dict) else None
        if not isinstance(recipes, dict):
            ok = False
            violations.append({"code": "craft_recipes_missing", "reason": "recipes_v1.json missing/invalid"})
            recipes = {}
        for rid in sorted(recipes.keys()):
            rec = recipes.get(rid)
            if not isinstance(rec, dict):
                continue
            if str(rec.get("out_type") or "") != "equipment":
                continue
            out_key = str(rec.get("out") or "")
            if not out_key:
                ok = False
                violations.append({"code": "craft_equipment_missing_out_key", "recipe_id": str(rid)})
                continue
            craft_equipment_total += 1
            cls = classify_item_key(key=out_key, repo_root=repo_root, law=law)
            if str(cls.get("item_class")) != "SQUAD_GEAR":
                ok = False
                violations.append({
                    "code": "craft_equipment_out_not_squad_gear",
                    "recipe_id": str(rid),
                    "out_key": out_key,
                    "classified_as": str(cls.get("item_class") or ""),
                })
            if cls.get("tier") is None:
                ok = False
                violations.append({"code": "craft_equipment_out_missing_tier", "recipe_id": str(rid), "out_key": out_key})

        if str(reg.get("active_gear_law_contract_path") or "") != "game/contracts/game_gear_law_contract_v1.json":
            ok = False
            violations.append({"code": "registry_points_elsewhere", "path": str(reg.get("active_gear_law_contract_path") or "")})

    report = {
        "schema": "game_gear_law_proof_v1",
        "ok": bool(ok),
        "contract_sha256": str(sha),
        "registry": {
            "active_gear_law_contract_path": str(reg.get("active_gear_law_contract_path") or "") if isinstance(reg, dict) else ""
        },
        "checked": {
            "squad_gear_keys_total": int(squad_total),
            "hero_gear_templates_total": int(hero_total),
            # Backward-compat alias: older consumers might have expected this name.
            "checked_templates_total": int(hero_total),
            "craft_equipment_outputs_total": int(craft_equipment_total),
        },
        "violations_total": int(len(violations)),
        "violations": list(violations),
    }

    out_p = work_root / "reports" / "game_gear_law_proof.json"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(canonical_dumps(report), encoding="utf-8")


def _parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Export game gear law proof")
    ap.add_argument("--work-root", required=True)
    return ap.parse_args()


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_gear_law_proof(repo_root=repo_root, work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
