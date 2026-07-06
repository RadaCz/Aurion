"""Gear drop tables proof.

Fail-closed, deterministic audit for content-driven hero gear drops.

Writes reports/game_gear_drop_tables_proof.json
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


def _load_rarity_order(repo_root: Path) -> List[str]:
    law_path = repo_root / "game" / "contracts" / "game_gear_law_contract_v1.json"
    law = _read_json_dict(law_path)
    hero = law.get("hero_gear_rules") if isinstance(law.get("hero_gear_rules"), dict) else {}
    ro = hero.get("rarity_order") if isinstance(hero.get("rarity_order"), list) else []
    out: List[str] = []
    for x in ro:
        if isinstance(x, str) and x:
            out.append(x)
    return out


def build_game_gear_drop_tables_proof(*, repo_root: Path) -> Dict[str, Any]:
    """Return proof object.

    Deterministic: depends only on repo content.
    """
    violations: List[ProofViolation] = []
    rarity_order = _load_rarity_order(repo_root)
    if len(rarity_order) == 0:
        violations.append(ProofViolation(code="missing_rarity_order", detail="gear law hero_gear_rules.rarity_order missing/empty"))

    tables_path = repo_root / "game" / "content" / "gear_drop_tables_v1.json"
    doc = _read_json_dict(tables_path)
    if str(doc.get("schema") or "") != "gear_drop_tables_v1":
        violations.append(ProofViolation(code="gear_drop_tables_schema_mismatch", detail="missing or invalid schema gear_drop_tables_v1"))
        doc = {}

    hero = doc.get("hero_gear_drops") if isinstance(doc.get("hero_gear_drops"), dict) else {}
    dtt = hero.get("dungeon_tier_tables") if isinstance(hero.get("dungeon_tier_tables"), dict) else {}
    if not isinstance(dtt, dict) or len(dtt) == 0:
        violations.append(ProofViolation(code="missing_dungeon_tier_tables", detail="hero_gear_drops.dungeon_tier_tables missing/empty"))
        dtt = {}

    tiers_checked = 0
    for tier_key in sorted([str(k) for k in dtt.keys()]):
        table = dtt.get(tier_key)
        if not isinstance(table, dict):
            violations.append(ProofViolation(code="tier_table_not_object", detail=f"tier {tier_key} table is not an object"))
            continue
        rw = table.get("rarity_weights") if isinstance(table.get("rarity_weights"), dict) else {}
        if not isinstance(rw, dict) or len(rw) == 0:
            violations.append(ProofViolation(code="tier_missing_rarity_weights", detail=f"tier {tier_key} rarity_weights missing/empty"))
            continue

        # Unknown rarity keys are disallowed (prevents silent drift).
        if len(rarity_order) > 0:
            for k in sorted([str(x) for x in rw.keys()]):
                if k not in rarity_order:
                    violations.append(ProofViolation(code="unknown_rarity_key", detail=f"tier {tier_key} has unknown rarity key: {k}"))

        # Coverage: every rarity in rarity_order must exist and be int >= 0.
        total_positive = 0
        for r in rarity_order:
            if r not in rw:
                violations.append(ProofViolation(code="rarity_weight_missing", detail=f"tier {tier_key} missing weight for rarity: {r}"))
                continue
            v = rw.get(r)
            vi = int(v) if isinstance(v, int) else None
            if vi is None:
                violations.append(ProofViolation(code="rarity_weight_not_int", detail=f"tier {tier_key} weight for {r} is not int"))
                continue
            if vi < 0:
                violations.append(ProofViolation(code="rarity_weight_negative", detail=f"tier {tier_key} weight for {r} is negative"))
                continue
            if vi > 0:
                total_positive += vi
        if len(rarity_order) > 0 and total_positive <= 0:
            violations.append(ProofViolation(code="tier_total_weight_nonpositive", detail=f"tier {tier_key} total positive weight <= 0"))

        tiers_checked += 1

    gear_path = repo_root / "game" / "content" / "gear_v1.json"
    gear_doc = _read_json_dict(gear_path)
    templates = gear_doc.get("gear_templates") if isinstance(gear_doc.get("gear_templates"), list) else []
    by_rarity: Dict[str, List[str]] = {}
    for t in templates:
        if not isinstance(t, dict):
            continue
        rid = str(t.get("id") or "")
        rr = str(t.get("rarity") or "")
        if rid and rr:
            by_rarity.setdefault(rr, []).append(rid)

    for tier_key in sorted([str(k) for k in dtt.keys()]):
        table = dtt.get(tier_key)
        if not isinstance(table, dict):
            continue
        rw = table.get("rarity_weights") if isinstance(table.get("rarity_weights"), dict) else {}
        for r in rarity_order:
            if int(rw.get(r) or 0) > 0 and len(by_rarity.get(r, [])) == 0:
                violations.append(
                    ProofViolation(
                        code="rarity_weight_without_template",
                        detail=f"tier {tier_key} positive weight for {r} but no gear_templates entry",
                    )
                )

    obj: Dict[str, Any] = {
        "schema": "game_gear_drop_tables_proof_v1",
        "ok": len(violations) == 0,
        "rarity_order": list(rarity_order),
        "tiers_checked": int(tiers_checked),
        "violations_total": int(len(violations)),
        "violations": [{"code": v.code, "detail": v.detail} for v in violations],
    }
    return obj


def write_game_gear_drop_tables_proof(*, work_root: Path) -> Path:
    repo_root = Path(__file__).resolve().parents[1]
    report = build_game_gear_drop_tables_proof(repo_root=repo_root)
    out_path = Path(work_root) / "reports" / "game_gear_drop_tables_proof.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(canonical_dumps(report) + "\n", encoding="utf-8")
    return out_path


def main(argv: Optional[List[str]] = None) -> int:
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--work-root", required=True)
    ns = p.parse_args(argv)
    write_game_gear_drop_tables_proof(work_root=Path(ns.work_root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
