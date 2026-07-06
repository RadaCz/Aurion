from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Tuple

from aurion_core.canonical_json import canonical_dumps

from game.gear.gear_law import classify_item_key, load_gear_law_contract


def _read_json(path: Path) -> Any:
    import json
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def _pick_weighted_key(*, weights: Dict[str, int], roll_int: int) -> str:
    if not isinstance(weights, dict) or len(weights) == 0:
        raise AssertionError("LOOT_EVIDENCE_EMPTY_WEIGHTS")
    items: List[Tuple[str, int]] = []
    total = 0
    for k, w in sorted(weights.items(), key=lambda kv: str(kv[0])):
        wi = int(w) if isinstance(w, int) else 0
        if wi > 0:
            items.append((str(k), wi))
            total += wi
    if total <= 0:
        raise AssertionError("LOOT_EVIDENCE_TOTAL_WEIGHT_NONPOSITIVE")
    pick = int(roll_int) % total
    acc = 0
    for k, wi in items:
        acc += wi
        if pick < acc:
            return k
    raise AssertionError("LOOT_EVIDENCE_PICK_FAILED")


def export_game_loot_drop_evidence(*, repo_root: Path, work_root: Path) -> None:
    violations: List[Dict[str, Any]] = []
    ok = True

    # Load Gear Law (used to validate rarity order + to prevent SQUAD_GEAR drops).
    try:
        gear_law = load_gear_law_contract(repo_root=repo_root)
    except AssertionError as e:
        gear_law = {}
        ok = False
        violations.append({"code": "gear_law_load_failed", "reason": str(e)})

    loot_p = repo_root / "game" / "content" / "loot_tables_v1.json"
    loot_obj = _read_json(loot_p)
    if not isinstance(loot_obj, dict) or str(loot_obj.get("schema") or "") != "loot_tables_v1":
        ok = False
        violations.append({"code": "loot_tables_missing_or_bad_schema"})
        loot_obj = {}

    # Load loot tables contract (fail-closed: loot evidence is not "OK" if contract missing).
    contract_obj: Dict[str, Any] = {}
    contract_schema = ""
    contract_path = ""
    c = loot_obj.get("contract") if isinstance(loot_obj.get("contract"), dict) else {}
    if isinstance(c, dict):
        contract_schema = str(c.get("schema") or "")
        contract_path = str(c.get("path") or "")
    if contract_schema != "game_loot_tables_contract_v1" or not contract_path:
        ok = False
        violations.append({"code": "loot_contract_marker_missing_or_bad"})
    else:
        cp = repo_root / Path(contract_path)
        co = _read_json(cp)
        if not isinstance(co, dict) or str(co.get("schema") or "") != "game_loot_tables_contract_v1":
            ok = False
            violations.append({"code": "loot_contract_missing_or_bad_schema"})
        else:
            contract_obj = co

    gear_p = repo_root / "game" / "content" / "gear_v1.json"
    gear_obj = _read_json(gear_p)
    temps = gear_obj.get("gear_templates") if isinstance(gear_obj, dict) else None
    if not isinstance(temps, list):
        ok = False
        violations.append({"code": "gear_templates_missing"})
        temps = []

    # Build rarity pools
    rarity_to_ids: Dict[str, List[str]] = {}
    for it in temps:
        if isinstance(it, dict):
            rid = str(it.get("rarity") or "")
            tid = str(it.get("id") or "")
            if rid and tid:
                rarity_to_ids.setdefault(rid, []).append(tid)
    for k in list(rarity_to_ids.keys()):
        rarity_to_ids[k] = sorted(rarity_to_ids[k])

    # Validate template rarities against Gear Law.
    if isinstance(gear_law, dict):
        hero_rules = gear_law.get("hero_gear_rules") if isinstance(gear_law.get("hero_gear_rules"), dict) else {}
        rarity_order = hero_rules.get("rarity_order") if isinstance(hero_rules.get("rarity_order"), list) else []
        allowed = {str(x) for x in rarity_order if isinstance(x, str) and x}
        for r in sorted(rarity_to_ids.keys()):
            if allowed and str(r) not in allowed:
                ok = False
                violations.append({"code": "hero_template_rarity_not_allowed", "rarity": str(r)})

    hero = loot_obj.get("hero_gear_drops") if isinstance(loot_obj.get("hero_gear_drops"), dict) else {}
    dtt = hero.get("dungeon_tier_tables") if isinstance(hero.get("dungeon_tier_tables"), dict) else {}

    # Contract validation for tier keys + rarity weight keys.
    tier_order: List[str] = []
    if isinstance(contract_obj, dict):
        to = contract_obj.get("dungeon_tier_order")
        if isinstance(to, list) and all(isinstance(x, str) and x for x in to):
            tier_order = [str(x) for x in to]
        else:
            ok = False
            violations.append({"code": "loot_contract_bad_tier_order"})

    if tier_order:
        missing = [t for t in tier_order if t not in dtt]
        extra = [t for t in sorted(dtt.keys(), key=lambda x: str(x)) if str(t) not in set(tier_order)]
        if missing:
            ok = False
            violations.append({"code": "loot_tables_missing_tiers", "tiers": list(missing)})
        if extra:
            ok = False
            violations.append({"code": "loot_tables_extra_tiers", "tiers": list(extra)})

    # Validate squad blueprint drops exist and never reference gear item keys.
    sb = loot_obj.get("squad_blueprint_drops") if isinstance(loot_obj.get("squad_blueprint_drops"), dict) else {}
    sb_dtt = sb.get("dungeon_tier_tables") if isinstance(sb.get("dungeon_tier_tables"), dict) else {}
    if not isinstance(sb_dtt, dict) or len(sb_dtt) == 0:
        ok = False
        violations.append({"code": "squad_blueprint_drops_missing_or_empty"})
        sb_dtt = {}

    bp_prefix = "bp_"
    if isinstance(contract_obj, dict):
        sbd = contract_obj.get("squad_blueprint_drop") if isinstance(contract_obj.get("squad_blueprint_drop"), dict) else {}
        if isinstance(sbd.get("blueprint_key_prefix"), str) and str(sbd.get("blueprint_key_prefix")):
            bp_prefix = str(sbd.get("blueprint_key_prefix"))

    for tier_s in sorted([k for k in sb_dtt.keys()], key=lambda x: str(x)):
        table = sb_dtt.get(tier_s)
        if not isinstance(table, dict):
            ok = False
            violations.append({"code": "squad_bp_tier_table_not_dict", "tier": str(tier_s)})
            continue
        bw = table.get("blueprint_weights") if isinstance(table.get("blueprint_weights"), dict) else {}
        if not isinstance(bw, dict) or len(bw) == 0:
            ok = False
            violations.append({"code": "squad_bp_weights_missing_or_empty", "tier": str(tier_s)})
            continue

        # Contract bounds for blueprint weights.
        wmin = 1
        wmax = 1000000
        if isinstance(contract_obj, dict):
            sbd = contract_obj.get("squad_blueprint_drop") if isinstance(contract_obj.get("squad_blueprint_drop"), dict) else {}
            if isinstance(sbd.get("weight_min"), int):
                wmin = int(sbd.get("weight_min"))
            if isinstance(sbd.get("weight_max"), int):
                wmax = int(sbd.get("weight_max"))

        for k, w in sorted(bw.items(), key=lambda kv: str(kv[0])):
            ks = str(k)
            if not ks.startswith(bp_prefix):
                ok = False
                violations.append({"code": "squad_bp_key_bad_prefix", "tier": str(tier_s), "key": ks, "expected_prefix": bp_prefix})

            wi = int(w) if isinstance(w, int) else 0
            if wi < wmin or wi > wmax:
                ok = False
                violations.append({"code": "squad_bp_weight_out_of_bounds", "tier": str(tier_s), "key": ks, "weight": int(wi)})

            # Absolutely forbid referencing any gear key directly in a blueprint drop table.
            if isinstance(gear_law, dict):
                cls = classify_item_key(key=ks, repo_root=repo_root, law=gear_law)
                if str(cls.get("item_class")) in ("SQUAD_GEAR", "HERO_GEAR"):
                    ok = False
                    violations.append({"code": "squad_bp_key_collides_with_gear_key", "tier": str(tier_s), "key": ks, "item_class": str(cls.get("item_class"))})

    rarity_distribution: Dict[str, Dict[str, int]] = {}
    drops_total = 0

    # Deterministic simulation: 256 trials per tier.
    for tier_s in sorted([k for k in dtt.keys()], key=lambda x: str(x)):
        table = dtt.get(tier_s)
        if not isinstance(table, dict):
            ok = False
            violations.append({"code": "tier_table_not_dict", "tier": str(tier_s)})
            continue
        rw = table.get("rarity_weights") if isinstance(table.get("rarity_weights"), dict) else {}

        # Validate rarity keys are in Gear Law order.
        if isinstance(gear_law, dict):
            hero_rules = gear_law.get("hero_gear_rules") if isinstance(gear_law.get("hero_gear_rules"), dict) else {}
            rarity_order = hero_rules.get("rarity_order") if isinstance(hero_rules.get("rarity_order"), list) else []
            allowed_rarities = {str(x) for x in rarity_order if isinstance(x, str) and x}
            for rk in sorted(rw.keys(), key=lambda x: str(x)):
                if allowed_rarities and str(rk) not in allowed_rarities:
                    ok = False
                    violations.append({"code": "loot_rarity_not_allowed", "tier": str(tier_s), "rarity": str(rk)})

        # Validate weights are positive ints within contract bounds.
        if isinstance(contract_obj, dict):
            hd = contract_obj.get("hero_gear_drop") if isinstance(contract_obj.get("hero_gear_drop"), dict) else {}
            wmin = int(hd.get("rarity_weight_min")) if isinstance(hd.get("rarity_weight_min"), int) else 1
            wmax = int(hd.get("rarity_weight_max")) if isinstance(hd.get("rarity_weight_max"), int) else 1000000
            for rk, w in sorted(rw.items(), key=lambda kv: str(kv[0])):
                wi = int(w) if isinstance(w, int) else 0
                if wi < wmin or wi > wmax:
                    ok = False
                    violations.append({"code": "loot_rarity_weight_out_of_bounds", "tier": str(tier_s), "rarity": str(rk), "weight": int(wi)})
        tier_dist: Dict[str, int] = {}
        for i in range(256):
            seed_material = {"kind": "loot_drop_sim_v1", "tier": str(tier_s), "i": int(i)}
            seed_hex = hashlib.sha256(canonical_dumps(seed_material).encode("utf-8")).hexdigest()
            roll_int = int(seed_hex[:8], 16)
            try:
                rarity = _pick_weighted_key(weights=rw, roll_int=roll_int)
            except (AssertionError, ValueError, TypeError) as e:
                ok = False
                violations.append({"code": "rarity_pick_failed", "tier": str(tier_s), "reason": str(e)})
                break

            # Validate pool exists for selected rarity
            if str(rarity) not in rarity_to_ids or len(rarity_to_ids[str(rarity)]) == 0:
                ok = False
                violations.append({"code": "no_templates_for_rarity", "tier": str(tier_s), "rarity": str(rarity)})
                # Still count as attempted drop
                tier_dist[str(rarity)] = int(tier_dist.get(str(rarity), 0)) + 1
                drops_total += 1
                continue

            tier_dist[str(rarity)] = int(tier_dist.get(str(rarity), 0)) + 1
            drops_total += 1
        rarity_distribution[str(tier_s)] = dict(sorted(tier_dist.items(), key=lambda kv: str(kv[0])))

    # Content hash for evidence
    loot_sha = ""
    try:
        loot_sha = hashlib.sha256(loot_p.read_bytes()).hexdigest()
    except (OSError, ValueError, TypeError):
        loot_sha = ""

    report = {
        "schema": "game_loot_drop_evidence_v1",
        "ok": bool(ok),
        "contract": {
            "schema": str(contract_schema),
            "path": str(contract_path),
        },
        "loot_tables_sha256": str(loot_sha),
        "drops_total": int(drops_total),
        "rarity_distribution": dict(rarity_distribution),
        "violations_total": int(len(violations)),
        "violations": list(violations),
    }

    out_p = work_root / "reports" / "game_loot_drop_evidence.json"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(canonical_dumps(report), encoding="utf-8")


def _parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Export loot drop evidence (deterministic)")
    ap.add_argument("--work-root", required=True)
    return ap.parse_args()


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_loot_drop_evidence(repo_root=repo_root, work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
