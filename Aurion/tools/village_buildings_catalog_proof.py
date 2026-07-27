from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from aurion_core.canonical_json import canonical_dumps


@dataclass(frozen=True)
class _Issue:
    code: str
    detail: str


_REQUIRED_REASON_CODES: Set[str] = {
    # new hard gates
    "village_upgrade_contract_invalid",
    "build_legacy_disabled",
    # existing upgrade rejects (UI expects these)
    "village_not_owned",
    "building_unknown",
    "building_max_level_reached",
    "not_enough_resources",
    "village_upgrade_already_in_progress",
}


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return obj if isinstance(obj, dict) else {}


def _building_max_level(spec: Dict[str, Any], *, max_contract: int) -> int:
    v = spec.get("max_level")
    if v is None:
        v = spec.get("maxLevel")
    try:
        m = int(v or 0)
    except (OSError, ValueError, TypeError):
        m = 0
    if m <= 0:
        m = int(max_contract) if int(max_contract) > 0 else 0
    return max(0, int(m))


def _validate_costs_via_engine_ssot(bid: str, max_lvl: int, issues: List[_Issue]) -> None:
    """Validate a building's per-level upgrade cost + duration against the engine's SSOT.

    The static village_rules.upgrade_cost_by_building_level / _duration tables are a SECONDARY
    artifact; the source of truth the game actually charges is game/mvp/economy_costs
    (tick_runner._build_costs -> build_cost; build_duration_ticks). Some buildable buildings
    (granary, market) resolve valid costs through that SSOT but were never added to the static
    tables. When a building is absent from the static tables, prove it is genuinely upgradeable
    by checking the SSOT resolves complete, non-negative int costs + a positive duration at every
    level — exactly what a player is charged. Deterministic: both functions are pure formulas.
    """
    from game.mvp.economy_costs import build_cost, build_duration_ticks

    for lvl in range(1, int(max_lvl) + 1):
        cc = build_cost(bid, lvl)
        if not isinstance(cc, dict):
            issues.append(_Issue("upgrade_cost_missing_level", f"{bid}: SSOT missing cost for level {lvl}"))
            continue
        for rk in ("wood", "clay", "iron", "food"):
            if rk not in cc:
                issues.append(_Issue("upgrade_cost_missing_key", f"{bid}: level {lvl} missing {rk}"))
                continue
            try:
                v = int(cc.get(rk) or 0)
            except (OSError, ValueError, TypeError):
                issues.append(_Issue("upgrade_cost_not_int", f"{bid}: level {lvl} {rk} not int"))
                continue
            if v < 0:
                issues.append(_Issue("upgrade_cost_negative", f"{bid}: level {lvl} {rk} negative"))
        try:
            dt = int(build_duration_ticks(lvl))
        except (OSError, ValueError, TypeError):
            dt = 0
        if dt <= 0:
            issues.append(_Issue("upgrade_duration_invalid", f"{bid}: level {lvl} duration <= 0"))


def export_village_buildings_catalog_proof(*, repo_root: Path, work_root: Path) -> Path:
    """Generate village_buildings_catalog_proof.json.

    Deterministic:
      - no time/random
      - sorted keys and stable output via canonical_dumps
    """

    issues: List[_Issue] = []

    buildings_p = repo_root / "game" / "content" / "villages" / "buildings_v1.json"
    contract_p = repo_root / "game" / "contracts" / "game_contract_v0.json"
    reasons_p = repo_root / "game" / "content" / "ui" / "reasons_v1.json"

    cat = _read_json(buildings_p)
    ctr = _read_json(contract_p)
    reasons_doc = _read_json(reasons_p)

    bmap = cat.get("buildings") if isinstance(cat, dict) else None
    if not isinstance(bmap, dict):
        issues.append(_Issue("building_catalog_invalid", "buildings_v1.json missing buildings map"))
        bmap = {}

    vr = ctr.get("village_rules") if isinstance(ctr, dict) else None
    if not isinstance(vr, dict):
        issues.append(_Issue("village_rules_missing", "game_contract_v0.json missing village_rules"))
        vr = {}

    try:
        max_contract = int(vr.get("max_building_level") or 0)
    except (OSError, ValueError, TypeError):
        max_contract = 0

    costs_all = vr.get("upgrade_cost_by_building_level")
    if not isinstance(costs_all, dict):
        issues.append(_Issue("upgrade_cost_table_missing", "village_rules.upgrade_cost_by_building_level missing"))
        costs_all = {}

    durs_all = vr.get("upgrade_duration_ticks_by_building_level")
    if not isinstance(durs_all, dict):
        issues.append(_Issue("upgrade_duration_table_missing", "village_rules.upgrade_duration_ticks_by_building_level missing"))
        durs_all = {}

    # Validate building ids and contract coverage
    for bid in sorted([k for k in bmap.keys() if isinstance(k, str)]):
        if not bid:
            issues.append(_Issue("building_id_invalid", "empty building id"))
            continue
        spec = bmap.get(bid)
        if not isinstance(spec, dict):
            issues.append(_Issue("building_spec_invalid", f"{bid}: spec is not an object"))
            continue

        max_lvl = _building_max_level(spec, max_contract=max_contract)
        if max_lvl <= 0:
            issues.append(_Issue("building_max_level_invalid", f"{bid}: max_level is not positive"))
            continue

        bc = costs_all.get(bid)
        bd = durs_all.get(bid)
        if not isinstance(bc, dict) or not isinstance(bd, dict):
            # Absent from the static contract tables. Those are a SECONDARY artifact — the engine
            # charges via the game/mvp/economy_costs SSOT (tick_runner._build_costs). granary/market
            # build fine in-game through it but were never tabled. Validate against the SSOT instead
            # of failing on a stale, incomplete table.
            _validate_costs_via_engine_ssot(bid, int(max_lvl), issues)
            continue

        for lvl in range(1, int(max_lvl) + 1):
            cc = bc.get(str(lvl))
            if not isinstance(cc, dict):
                issues.append(_Issue("upgrade_cost_missing_level", f"{bid}: missing cost for level {lvl}"))
                continue
            for rk in ("wood", "clay", "iron", "food"):
                if rk not in cc:
                    issues.append(_Issue("upgrade_cost_missing_key", f"{bid}: level {lvl} missing {rk}"))
                    continue
                try:
                    v = int(cc.get(rk) or 0)
                except (OSError, ValueError, TypeError):
                    issues.append(_Issue("upgrade_cost_not_int", f"{bid}: level {lvl} {rk} not int"))
                    continue
                if v < 0:
                    issues.append(_Issue("upgrade_cost_negative", f"{bid}: level {lvl} {rk} negative"))

            dd = bd.get(str(lvl))
            try:
                dt = int(dd or 0)
            except (OSError, ValueError, TypeError):
                dt = 0
            if dt <= 0:
                issues.append(_Issue("upgrade_duration_invalid", f"{bid}: level {lvl} duration <= 0"))

    # Validate required reason codes
    reasons = reasons_doc.get("reasons")
    if not isinstance(reasons, dict):
        issues.append(_Issue("reasons_invalid", "reasons_v1.json missing reasons map"))
        reasons = {}
    for code in sorted(_REQUIRED_REASON_CODES):
        if code not in reasons:
            issues.append(_Issue("reason_code_missing", f"missing reason code: {code}"))

    ok = len(issues) == 0
    rep = {
        "schema": "village_buildings_catalog_proof_v1",
        "ok": bool(ok),
        "buildings_total": int(len([k for k in bmap.keys() if isinstance(k, str)])),
        "issues_total": int(len(issues)),
        "issues": [
            {"code": i.code, "detail": i.detail}
            for i in issues
        ],
    }

    out_p = work_root / "reports" / "village_buildings_catalog_proof.json"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(canonical_dumps(rep) + "\n", encoding="utf-8")
    return out_p
