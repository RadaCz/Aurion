from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple


class GearLawError(AssertionError):
    """Fail-closed error for gear law violations / missing contract."""


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def load_gear_law_contract(*, repo_root: Path) -> Dict[str, Any]:
    p = repo_root / "game" / "contracts" / "game_gear_law_contract_v1.json"
    obj = _read_json(p)
    if not isinstance(obj, dict) or str(obj.get("schema") or "") != "game_gear_law_contract_v1":
        raise GearLawError("gear_law_contract_invalid")

    squad_rules = obj.get("squad_gear_rules")
    hero_rules = obj.get("hero_gear_rules")
    if not isinstance(squad_rules, dict) or not isinstance(hero_rules, dict):
        raise GearLawError("gear_law_contract_missing_rules")

    for k in ("blueprint_required", "salvage_allowed", "rarity_allowed", "rng_stats_allowed"):
        if k not in squad_rules or not isinstance(squad_rules.get(k), bool):
            raise GearLawError("gear_law_contract_bad_squad_rules")
        if k not in hero_rules or not isinstance(hero_rules.get(k), bool):
            raise GearLawError("gear_law_contract_bad_hero_rules")

    rarity_order = hero_rules.get("rarity_order")
    if not isinstance(rarity_order, list) or not all(isinstance(x, str) and x for x in rarity_order):
        raise GearLawError("gear_law_contract_bad_rarity_order")

    salvage_map = hero_rules.get("salvage_yield_map")
    if not isinstance(salvage_map, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in salvage_map.items()):
        raise GearLawError("gear_law_contract_bad_salvage_yield_map")

    tier_order = obj.get("squad_tier_order")
    if not isinstance(tier_order, list) or not all(isinstance(x, str) and x for x in tier_order):
        raise GearLawError("gear_law_contract_bad_tier_order")

    suffix_map = obj.get("squad_tier_detect_suffix_map")
    if not isinstance(suffix_map, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in suffix_map.items()):
        raise GearLawError("gear_law_contract_bad_suffix_map")

    if not isinstance(obj.get("squad_salvage_reject_code"), str) or not str(obj.get("squad_salvage_reject_code") or ""):
        raise GearLawError("gear_law_contract_missing_squad_reject_code")
    if not isinstance(obj.get("hero_salvage_reject_code"), str) or not str(obj.get("hero_salvage_reject_code") or ""):
        raise GearLawError("gear_law_contract_missing_hero_reject_code")

    shard_recipe = obj.get("shard_recipe")
    if not isinstance(shard_recipe, dict):
        raise GearLawError("gear_law_contract_missing_shard_recipe")
    if not isinstance(shard_recipe.get("shards_required"), int) or int(shard_recipe.get("shards_required")) <= 0:
        raise GearLawError("gear_law_contract_bad_shard_recipe")
    if not isinstance(shard_recipe.get("output"), str) or not str(shard_recipe.get("output") or ""):
        raise GearLawError("gear_law_contract_bad_shard_recipe")

    hero_tokens = obj.get("hero_shard_token_order")
    if not isinstance(hero_tokens, list) or not all(isinstance(x, str) and x for x in hero_tokens):
        raise GearLawError("gear_law_contract_bad_hero_shard_token_order")

    return obj


def load_game_law_registry(*, repo_root: Path) -> Dict[str, Any]:
    p = repo_root / "game" / "config" / "game_law_registry_v1.json"
    obj = _read_json(p)
    if not isinstance(obj, dict) or str(obj.get("schema") or "") != "game_law_registry_v1":
        raise GearLawError("game_law_registry_invalid")
    contract_path = str(obj.get("active_gear_law_contract_path") or "")
    if not contract_path:
        raise GearLawError("game_law_registry_missing_contract_path")
    cp = repo_root / Path(contract_path)
    if not cp.exists() or not cp.is_file():
        raise GearLawError("game_law_registry_contract_path_missing")
    return obj


def contract_sha256(*, repo_root: Path) -> str:
    p = repo_root / "game" / "contracts" / "game_gear_law_contract_v1.json"
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return h.hexdigest()


def _load_squad_gear_keys(*, repo_root: Path) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    items_p = repo_root / "game" / "content" / "items" / "gear_v1.json"
    items_obj = _read_json(items_p)
    if not isinstance(items_obj, dict):
        return {}, {}
    gear = items_obj.get("gear") if isinstance(items_obj.get("gear"), dict) else {}
    return items_obj, gear if isinstance(gear, dict) else {}


def _load_hero_gear_templates(*, repo_root: Path) -> Dict[str, Dict[str, Any]]:
    p = repo_root / "game" / "content" / "gear_v1.json"
    obj = _read_json(p)
    if not isinstance(obj, dict):
        return {}
    temps = obj.get("gear_templates")
    if not isinstance(temps, list):
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    for it in temps:
        if isinstance(it, dict):
            tid = str(it.get("id") or "")
            if tid:
                out[tid] = it
    return out


def _detect_squad_tier(*, key: str, law: Dict[str, Any]) -> Optional[str]:
    suffix_map = law.get("squad_tier_detect_suffix_map") if isinstance(law.get("squad_tier_detect_suffix_map"), dict) else {}
    if not isinstance(suffix_map, dict):
        return None
    for suf, tier in sorted(suffix_map.items(), key=lambda kv: str(kv[0])):
        if isinstance(suf, str) and isinstance(tier, str) and key.endswith(suf):
            return tier
    return None


def classify_item_key(*, key: str, repo_root: Path, law: Dict[str, Any]) -> Dict[str, Any]:
    key_s = str(key or "")
    if not key_s:
        return {"item_class": "UNKNOWN", "tier": None, "rarity": None, "source_system": "unknown"}

    _items_obj, squad_keys = _load_squad_gear_keys(repo_root=repo_root)
    if key_s in squad_keys:
        tier = _detect_squad_tier(key=key_s, law=law)
        return {
            "item_class": "SQUAD_GEAR",
            "tier": tier,
            "rarity": None,
            "source_system": "heroes_equipment_key",
        }

    hero_templates = _load_hero_gear_templates(repo_root=repo_root)
    if key_s in hero_templates:
        rarity = str(hero_templates[key_s].get("rarity") or "")
        return {
            "item_class": "HERO_GEAR",
            "tier": None,
            "rarity": rarity or None,
            "source_system": "inventory_json_gear_template",
        }

    return {"item_class": "UNKNOWN", "tier": None, "rarity": None, "source_system": "unknown"}


def classify_gear_item(
    *,
    key: str,
    item_doc: Optional[Dict[str, Any]],
    repo_root: Path,
    law: Dict[str, Any],
) -> Dict[str, Any]:
    """Classify a concrete equipment item under Gear Law.

    This is stricter than classify_item_key():
    - Tier suffix (_t1/_t2/_t3 via contract map) => SQUAD_GEAR (fail-fast if tier cannot be derived)
    - Hero gear requires an explicit rarity on the item_doc (fail-fast otherwise)
    - If classification is not unambiguous => UNKNOWN

    Returns the same dict shape as classify_item_key().
    """

    key_s = str(key or "")
    if not key_s:
        return {"item_class": "UNKNOWN", "tier": None, "rarity": None, "source_system": "unknown"}

    # 1) Contract-driven tier detection dominates (suffix => squad gear).
    tier = _detect_squad_tier(key=key_s, law=law)
    if tier is not None:
        return {
            "item_class": "SQUAD_GEAR",
            "tier": tier,
            "rarity": None,
            "source_system": "equipment_doc_suffix",
        }

    # 2) Hero gear must be an explicit hero template id AND must carry explicit rarity.
    hero_templates = _load_hero_gear_templates(repo_root=repo_root)
    if key_s in hero_templates:
        rarity = None
        if isinstance(item_doc, dict):
            rr = item_doc.get("rarity")
            if isinstance(rr, str) and rr:
                rarity = rr
        if rarity is None:
            return {"item_class": "UNKNOWN", "tier": None, "rarity": None, "source_system": "missing_rarity"}
        return {
            "item_class": "HERO_GEAR",
            "tier": None,
            "rarity": str(rarity),
            "source_system": "equipment_doc_rarity",
        }

    # 3) Anything else is unknown.
    return {"item_class": "UNKNOWN", "tier": None, "rarity": None, "source_system": "unknown"}


def mirror_rarity_shards_into_shards(*, hero: Dict[str, Any], law: Dict[str, Any]) -> None:
    """Back-compat mirror: keep hero['shards'] as a derived view.

    Legacy systems historically used hero['shards'] for tier shards (shard_t1/t2/t3)
    and, later, for rarity shards (uncommon_shard...).

    In v295+, SSOT surfaces are separated:
      - hero['tier_shards']   : only tier shard tokens (e.g. shard_t1)
      - hero['rarity_shards'] : only hero rarity shard tokens (contract.hero_shard_token_order)

    hero['shards'] is treated as a derived, back-compat view.
    """

    _ = law
    if not isinstance(hero, dict):
        return
    ensure_shard_namespaces(hero=hero, law=law)
    derive_legacy_shards_view(hero=hero, law=law)


def ensure_shard_namespaces(*, hero: Dict[str, Any], law: Dict[str, Any]) -> None:
    """Ensure SSOT shard namespaces exist and migrate legacy hero['shards'] if needed."""

    if not isinstance(hero, dict):
        return

    tier_shards = hero.get("tier_shards")
    if not isinstance(tier_shards, dict):
        tier_shards = {}
        hero["tier_shards"] = tier_shards

    rarity_shards = hero.get("rarity_shards")
    if not isinstance(rarity_shards, dict):
        rarity_shards = {}
        hero["rarity_shards"] = rarity_shards

    # Migrate legacy hero['shards'] only if namespaces are still empty-ish.
    legacy = hero.get("shards")
    if not isinstance(legacy, dict):
        return

    tokens = law.get("hero_shard_token_order") if isinstance(law.get("hero_shard_token_order"), list) else []
    token_set = set([str(t) for t in tokens if isinstance(t, str) and t])

    for k in sorted(legacy.keys()):
        sk = str(k)
        try:
            vv = int(legacy.get(k) or 0)
        except (OSError, ValueError, TypeError, KeyError):
            vv = 0

        if sk.startswith("shard_t"):
            if sk not in tier_shards:
                tier_shards[sk] = int(vv)
            continue
        if sk in token_set:
            if sk not in rarity_shards:
                rarity_shards[sk] = int(vv)
            continue
        # Unknown/legacy shard keys stay in tier_shards to preserve old crafting semantics.
        if sk not in tier_shards:
            tier_shards[sk] = int(vv)


def derive_legacy_shards_view(*, hero: Dict[str, Any], law: Dict[str, Any]) -> None:
    """Derive hero['shards'] from tier_shards + rarity_shards deterministically."""

    if not isinstance(hero, dict):
        return
    tier_shards = hero.get("tier_shards") if isinstance(hero.get("tier_shards"), dict) else {}
    rarity_shards = hero.get("rarity_shards") if isinstance(hero.get("rarity_shards"), dict) else {}

    tokens = law.get("hero_shard_token_order") if isinstance(law.get("hero_shard_token_order"), list) else []
    token_set = set([str(t) for t in tokens if isinstance(t, str) and t])

    out: Dict[str, int] = {}
    for k in sorted(tier_shards.keys()):
        try:
            out[str(k)] = int(tier_shards.get(k) or 0)
        except (OSError, ValueError, TypeError, KeyError):
            out[str(k)] = 0
    for k in sorted(rarity_shards.keys()):
        sk = str(k)
        if sk not in token_set:
            # Fail-closed: ignore unknown keys in rarity_shards.
            continue
        try:
            out[sk] = int(rarity_shards.get(k) or 0)
        except (OSError, ValueError, TypeError, KeyError):
            out[sk] = 0
    hero["shards"] = out


def derive_flags(*, item_class: str, law: Dict[str, Any]) -> Dict[str, bool]:
    if str(item_class) == "SQUAD_GEAR":
        rules = law.get("squad_gear_rules") if isinstance(law.get("squad_gear_rules"), dict) else {}
    elif str(item_class) == "HERO_GEAR":
        rules = law.get("hero_gear_rules") if isinstance(law.get("hero_gear_rules"), dict) else {}
    else:
        rules = {}

    def _b(k: str) -> bool:
        return bool(rules.get(k)) if isinstance(rules.get(k), bool) else False

    return {
        "blueprint_required": _b("blueprint_required"),
        "salvage_allowed": _b("salvage_allowed"),
        "rarity_allowed": _b("rarity_allowed"),
        "rng_stats_allowed": _b("rng_stats_allowed"),
    }


def assert_item_action_allowed(*, item_class: str, action: str, law: Dict[str, Any], context: Dict[str, Any]) -> None:
    _ = dict(context)
    cls = str(item_class)
    act = str(action)
    if cls == "SQUAD_GEAR" and act == "SALVAGE":
        raise GearLawError(str(law.get("squad_salvage_reject_code") or "gear_law_squad_salvage_forbidden"))
    if cls == "HERO_GEAR" and act == "SALVAGE":
        flags = derive_flags(item_class=cls, law=law)
        if flags.get("salvage_allowed") is not True:
            raise GearLawError(str(law.get("hero_salvage_reject_code") or "gear_law_hero_salvage_forbidden"))
    if act == "SHARD_RECIPE" and cls != "HERO_GEAR":
        raise GearLawError("gear_law_shard_recipe_wrong_class")


def validate_hero_rarity(*, rarity: str, law: Dict[str, Any]) -> bool:
    hero_rules = law.get("hero_gear_rules") if isinstance(law.get("hero_gear_rules"), dict) else {}
    order = hero_rules.get("rarity_order") if isinstance(hero_rules.get("rarity_order"), list) else []
    return str(rarity) in [str(x) for x in order]


def hero_salvage_yield_token(*, rarity: str, law: Dict[str, Any]) -> Optional[str]:
    hero_rules = law.get("hero_gear_rules") if isinstance(law.get("hero_gear_rules"), dict) else {}
    mp = hero_rules.get("salvage_yield_map") if isinstance(hero_rules.get("salvage_yield_map"), dict) else {}
    if isinstance(mp, dict):
        v = mp.get(str(rarity))
        return str(v) if isinstance(v, str) and v else None
    return None

def hero_salvage_yield_amount(*, rarity: str, law: Dict[str, Any]) -> int:
    hero_rules = law.get("hero_gear_rules") if isinstance(law.get("hero_gear_rules"), dict) else {}
    mp = hero_rules.get("salvage_yield_amount_by_rarity") if isinstance(hero_rules.get("salvage_yield_amount_by_rarity"), dict) else {}
    v = mp.get(str(rarity))
    if isinstance(v, int) and v > 0:
        return int(v)
    return 1



def hero_shard_recipe_required(*, law: Dict[str, Any], token: Optional[str] = None) -> int:
    sr = law.get("shard_recipe") if isinstance(law.get("shard_recipe"), dict) else {}
    if token is not None:
        mp = sr.get("shards_required_by_token") if isinstance(sr.get("shards_required_by_token"), dict) else {}
        v2 = mp.get(str(token))
        if isinstance(v2, int) and v2 > 0:
            return int(v2)
    v = sr.get("shards_required")
    return int(v) if isinstance(v, int) and v > 0 else 0
