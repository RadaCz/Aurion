from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


class MarketLawError(AssertionError):
    """Fail-closed errors for market law."""


def _read_json(path: Path) -> Dict[str, Any]:
    obj = json.loads(path.read_text(encoding="utf-8"))
    return obj if isinstance(obj, dict) else {}


def load_game_law_registry(*, repo_root: Path) -> Dict[str, Any]:
    p = repo_root / "game" / "config" / "game_law_registry_v1.json"
    obj = _read_json(p)
    if not isinstance(obj, dict) or str(obj.get("schema") or "") != "game_law_registry_v1":
        raise MarketLawError("game_law_registry_invalid")
    return obj


def validate_market_law_contract(*, obj: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(obj, dict) or str(obj.get("schema") or "") != "game_market_law_contract_v1":
        raise MarketLawError("market_law_contract_invalid")
    rules = obj.get("hero_market_rules") if isinstance(obj.get("hero_market_rules"), dict) else {}
    if not isinstance(rules, dict):
        raise MarketLawError("market_law_missing_hero_market_rules")

    cur = str(rules.get("allowed_currency") or "")
    if cur != "GOLD":
        raise MarketLawError("market_law_bad_allowed_currency")

    if not isinstance(rules.get("forbid_equipped_listing"), bool):
        raise MarketLawError("market_law_bad_forbid_equipped_listing")
    if not isinstance(rules.get("allow_cancel"), bool):
        raise MarketLawError("market_law_bad_allow_cancel")

    def _need_int(name: str) -> int:
        v = rules.get(name)
        if not isinstance(v, int):
            raise MarketLawError(f"market_law_bad_{name}")
        return int(v)

    fee_bp_min = _need_int("fee_bp_min")
    fee_bp_max = _need_int("fee_bp_max")
    if fee_bp_min < 0 or fee_bp_max < fee_bp_min or fee_bp_max > 10000:
        raise MarketLawError("market_law_bad_fee_bp_range")

    fee_min_min = _need_int("fee_min_min")
    fee_min_max = _need_int("fee_min_max")
    if fee_min_min < 0 or fee_min_max < fee_min_min:
        raise MarketLawError("market_law_bad_fee_min_range")

    if not isinstance(rules.get("fee_sink_must_be_wallet_sink"), bool):
        raise MarketLawError("market_law_bad_fee_sink_constraint")

    return obj


def load_market_law_contract(*, repo_root: Path) -> Dict[str, Any]:
    reg = load_game_law_registry(repo_root=repo_root)
    cpath = str(reg.get("active_market_law_contract_path") or "").strip()
    if not cpath:
        # Back-compat: if registry key missing, fall back to the default contract path.
        cpath = "game/contracts/game_market_law_contract_v1.json"
    p = repo_root / Path(cpath)
    if not p.exists() or not p.is_file():
        raise MarketLawError("market_law_contract_path_missing")
    obj = _read_json(p)
    return validate_market_law_contract(obj=obj)


def hero_market_allowed_currency(*, contract: Dict[str, Any]) -> str:
    rules = contract.get("hero_market_rules") if isinstance(contract.get("hero_market_rules"), dict) else {}
    return str((rules or {}).get("allowed_currency") or "GOLD")


def hero_market_forbid_equipped_listing(*, contract: Dict[str, Any]) -> bool:
    rules = contract.get("hero_market_rules") if isinstance(contract.get("hero_market_rules"), dict) else {}
    return bool((rules or {}).get("forbid_equipped_listing") is True)


def hero_market_allow_cancel(*, contract: Dict[str, Any]) -> bool:
    rules = contract.get("hero_market_rules") if isinstance(contract.get("hero_market_rules"), dict) else {}
    return bool((rules or {}).get("allow_cancel") is True)


def hero_market_fee_constraints(*, contract: Dict[str, Any]) -> Dict[str, int]:
    rules = contract.get("hero_market_rules") if isinstance(contract.get("hero_market_rules"), dict) else {}
    out: Dict[str, int] = {}
    for k in ("fee_bp_min", "fee_bp_max", "fee_min_min", "fee_min_max"):
        v = rules.get(k)
        if isinstance(v, int):
            out[k] = int(v)
    return out


def hero_market_fee_sink_must_be_wallet_sink(*, contract: Dict[str, Any]) -> bool:
    rules = contract.get("hero_market_rules") if isinstance(contract.get("hero_market_rules"), dict) else {}
    return bool((rules or {}).get("fee_sink_must_be_wallet_sink") is True)
