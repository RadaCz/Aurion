"""Game market law proof.

Fail-closed, deterministic audit for HERO gear market rules.

Writes: reports/game_market_law_proof.json
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps


@dataclass(frozen=True)
class ProofViolation:
    code: str
    detail: str


def _read_json_dict(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    txt = path.read_text(encoding="utf-8")
    import json

    obj = json.loads(txt)
    return obj if isinstance(obj, dict) else {}


def build_game_market_law_proof(*, repo_root: Path, work_root: Path) -> Dict[str, Any]:
    """Return a deterministic proof object.

    Depends on:
      - repo content (contract + registry)
      - work_root world_config (to validate fee configuration)
    """

    violations: List[ProofViolation] = []

    # 1) Registry must point to a market law contract path.
    registry_path = repo_root / "game" / "config" / "game_law_registry_v1.json"
    registry = _read_json_dict(registry_path)
    if str(registry.get("schema") or "") != "game_law_registry_v1":
        violations.append(ProofViolation(code="game_law_registry_schema_mismatch", detail="registry schema must be game_law_registry_v1"))
        registry = {}

    contract_path = str(registry.get("active_market_law_contract_path") or "").strip()
    if not contract_path:
        violations.append(ProofViolation(code="market_law_registry_missing_contract_path", detail="active_market_law_contract_path missing"))
        contract_path = "game/contracts/game_market_law_contract_v1.json"

    contract_file = repo_root / Path(contract_path)
    contract = _read_json_dict(contract_file)
    if not contract_file.exists() or not contract_file.is_file():
        violations.append(ProofViolation(code="market_law_contract_path_missing", detail=f"missing: {contract_path}"))
        contract = {}

    if str(contract.get("schema") or "") != "game_market_law_contract_v1":
        violations.append(ProofViolation(code="market_law_contract_schema_mismatch", detail="contract schema must be game_market_law_contract_v1"))
        contract = {}

    rules = contract.get("hero_market_rules") if isinstance(contract.get("hero_market_rules"), dict) else {}
    if not isinstance(rules, dict) or len(rules) == 0:
        violations.append(ProofViolation(code="market_law_missing_hero_market_rules", detail="hero_market_rules missing/empty"))
        rules = {}

    # 2) Core fields must be valid.
    allowed_currency = str(rules.get("allowed_currency") or "")
    if allowed_currency != "GOLD":
        violations.append(ProofViolation(code="market_law_bad_allowed_currency", detail=f"allowed_currency={allowed_currency}"))

    forbid_equipped = rules.get("forbid_equipped_listing")
    if not isinstance(forbid_equipped, bool):
        violations.append(ProofViolation(code="market_law_bad_forbid_equipped_listing", detail="forbid_equipped_listing must be boolean"))

    allow_cancel = rules.get("allow_cancel")
    if not isinstance(allow_cancel, bool):
        violations.append(ProofViolation(code="market_law_bad_allow_cancel", detail="allow_cancel must be boolean"))

    def _get_int(name: str) -> Optional[int]:
        v = rules.get(name)
        if not isinstance(v, int):
            violations.append(ProofViolation(code="market_law_bad_int_field", detail=f"{name} must be int"))
            return None
        return int(v)

    fee_bp_min = _get_int("fee_bp_min")
    fee_bp_max = _get_int("fee_bp_max")
    if fee_bp_min is not None and fee_bp_max is not None:
        if fee_bp_min < 0 or fee_bp_max < fee_bp_min or fee_bp_max > 10000:
            violations.append(ProofViolation(code="market_law_bad_fee_bp_range", detail=f"range=[{fee_bp_min},{fee_bp_max}]"))

    fee_min_min = _get_int("fee_min_min")
    fee_min_max = _get_int("fee_min_max")
    if fee_min_min is not None and fee_min_max is not None:
        if fee_min_min < 0 or fee_min_max < fee_min_min:
            violations.append(ProofViolation(code="market_law_bad_fee_min_range", detail=f"range=[{fee_min_min},{fee_min_max}]"))

    sink_constraint = rules.get("fee_sink_must_be_wallet_sink")
    if not isinstance(sink_constraint, bool):
        violations.append(ProofViolation(code="market_law_bad_sink_constraint", detail="fee_sink_must_be_wallet_sink must be boolean"))
        sink_constraint = False

    # 3) Validate world_config fee config against contract bounds (fail-closed).
    # World config is SSOT for runtime fee wiring. Support both legacy and current shapes:
    #   - current: hero_market.{fee_bp, fee_min, fee_sink_account}
    #   - legacy:  hero_market.fee.{bp, min, sink}
    from game.mvp.world_config import load_world_config

    cfg = load_world_config(str(work_root))
    hero_market_cfg = cfg.get("hero_market") if isinstance(cfg, dict) else {}
    hero_market_cfg = hero_market_cfg if isinstance(hero_market_cfg, dict) else {}
    fee_bp: Any = hero_market_cfg.get("fee_bp")
    fee_min: Any = hero_market_cfg.get("fee_min")
    sink = str(hero_market_cfg.get("fee_sink_account") or "")

    # Legacy nested fee surface.
    fee_cfg = hero_market_cfg.get("fee") if isinstance(hero_market_cfg.get("fee"), dict) else {}
    fee_cfg = fee_cfg if isinstance(fee_cfg, dict) else {}
    if fee_bp is None:
        fee_bp = fee_cfg.get("bp")
    if fee_min is None:
        fee_min = fee_cfg.get("min")
    if not sink:
        sink = str(fee_cfg.get("sink") or "")

    if not isinstance(fee_bp, int):
        violations.append(ProofViolation(code="world_config_fee_bp_invalid", detail="hero_market.fee_bp must be int"))
    if not isinstance(fee_min, int):
        violations.append(ProofViolation(code="world_config_fee_min_invalid", detail="hero_market.fee_min must be int"))

    if isinstance(fee_bp, int) and fee_bp_min is not None and fee_bp_max is not None:
        if int(fee_bp) < int(fee_bp_min) or int(fee_bp) > int(fee_bp_max):
            violations.append(ProofViolation(code="world_config_fee_out_of_contract", detail=f"bp={fee_bp} not in [{fee_bp_min},{fee_bp_max}]"))

    if isinstance(fee_min, int) and fee_min_min is not None and fee_min_max is not None:
        if int(fee_min) < int(fee_min_min) or int(fee_min) > int(fee_min_max):
            violations.append(ProofViolation(code="world_config_fee_out_of_contract", detail=f"min={fee_min} not in [{fee_min_min},{fee_min_max}]"))

    if sink_constraint:
        wallet_cfg = cfg.get("wallet") if isinstance(cfg, dict) else {}
        wallet_cfg = wallet_cfg if isinstance(wallet_cfg, dict) else {}
        sinks_raw = wallet_cfg.get("sink_accounts") if isinstance(wallet_cfg.get("sink_accounts"), list) else []
        sinks = {str(x) for x in sinks_raw if isinstance(x, str) and x}
        if not sink or sink not in sinks:
            violations.append(ProofViolation(code="world_config_fee_sink_not_wallet_sink", detail=f"sink={sink}"))

    obj: Dict[str, Any] = {
        "schema": "game_market_law_proof_v1",
        "ok": len(violations) == 0,
        "registry_contract_path": str(contract_path),
        "allowed_currency": str(allowed_currency),
        "fee": {
            "contract": {
                "bp_min": fee_bp_min,
                "bp_max": fee_bp_max,
                "min_min": fee_min_min,
                "min_max": fee_min_max,
            },
            "world_config": {"fee_bp": fee_bp, "fee_min": fee_min, "fee_sink_account": str(sink)},
        },
        "violations_total": int(len(violations)),
        "violations": [{"code": v.code, "detail": v.detail} for v in violations],
    }
    return obj


def write_game_market_law_proof(*, work_root: Path) -> Path:
    repo_root = Path(__file__).resolve().parents[1]
    report = build_game_market_law_proof(repo_root=repo_root, work_root=Path(work_root))
    out_path = Path(work_root) / "reports" / "game_market_law_proof.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(canonical_dumps(report) + "\n", encoding="utf-8")
    return out_path


def main(argv: Optional[List[str]] = None) -> int:
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--work-root", required=True)
    ns = p.parse_args(argv)
    write_game_market_law_proof(work_root=Path(ns.work_root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
