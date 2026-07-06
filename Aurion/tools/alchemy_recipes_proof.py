from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from aurion_core.canonical_json import canonical_dumps


_SCHEMA = "alchemy_recipes_proof_v1"


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def export_alchemy_recipes_proof(*, work_root: Path) -> None:
    """Export a deterministic proof for alchemy recipe catalog.

    Contract:
    - Validates game/content/magic/alchemy_v1.json format.
    - Ensures recipe inputs are positive ints.
    - Ensures out_scroll is non-empty.
    - If learn_spell is provided, it must exist in spells_v1.json catalog.

    Output:
    - work_root/reports/alchemy_recipes_proof.json
    """

    work_root = Path(work_root)
    repo_root = Path(__file__).resolve().parents[1]

    alch_path = repo_root / "game" / "content" / "magic" / "alchemy_v1.json"
    spells_path = repo_root / "game" / "content" / "magic" / "spells_v1.json"
    battle_spells_path = repo_root / "game" / "content" / "battle" / "battle_spells_v1.json"

    alch_doc = _read_json(alch_path)
    spells_doc = _read_json(spells_path)
    battle_spells_doc = _read_json(battle_spells_path)
    spells = (spells_doc.get("spells") if isinstance(spells_doc, dict) else None) or {}
    battle_spells = (battle_spells_doc.get("spells") if isinstance(battle_spells_doc, dict) else None) or {}

    violations: List[Dict[str, Any]] = []

    if not isinstance(alch_doc, dict):
        violations.append({"code": "alchemy_missing_or_invalid", "path": str(alch_path)})
        alch_doc = {}

    recipes = alch_doc.get("recipes") if isinstance(alch_doc, dict) else None
    if not isinstance(recipes, dict) or not recipes:
        violations.append({"code": "alchemy_recipes_missing", "detail": "recipes must be a non-empty dict"})
        recipes = {}

    for rk in sorted(recipes.keys()):
        spec = recipes.get(rk)
        if not isinstance(rk, str) or not rk.strip():
            violations.append({"code": "recipe_key_invalid", "recipe_key": str(rk)})
            continue
        if not isinstance(spec, dict):
            violations.append({"code": "recipe_spec_invalid", "recipe_key": rk})
            continue

        inputs = spec.get("inputs")
        if not isinstance(inputs, dict) or not inputs:
            violations.append({"code": "recipe_inputs_missing", "recipe_key": rk})
            inputs = {}

        for ik in sorted(inputs.keys()):
            qty = inputs.get(ik)
            if not isinstance(ik, str) or not ik.strip():
                violations.append({"code": "input_key_invalid", "recipe_key": rk, "input": str(ik)})
                continue
            try:
                q = int(qty)
            except (ValueError, TypeError):
                q = 0
            if q <= 0:
                violations.append({"code": "input_qty_invalid", "recipe_key": rk, "input": ik, "qty": qty})

        out_scroll = str(spec.get("out_scroll") or "").strip()
        if not out_scroll:
            violations.append({"code": "out_scroll_missing", "recipe_key": rk})

        learn_spell = str(spec.get("learn_spell") or "").strip()
        if learn_spell and (str(learn_spell) not in spells) and (str(learn_spell) not in battle_spells):
            violations.append({"code": "learn_spell_unknown", "recipe_key": rk, "spell": learn_spell})

    report: Dict[str, Any] = {
        "schema": _SCHEMA,
        "ok": bool(len(violations) == 0),
        "violations_total": int(len(violations)),
        "violations": violations,
        "paths": {
            "alchemy": str(alch_path).replace("\\", "/"),
            "spells": str(spells_path).replace("\\", "/"),
            "battle_spells": str(battle_spells_path).replace("\\", "/"),
        },
        "recipes_total": int(len(recipes)),
    }

    out_dir = work_root / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "alchemy_recipes_proof.json").write_text(canonical_dumps(report) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--work-root", required=True)
    args = ap.parse_args()
    export_alchemy_recipes_proof(work_root=Path(str(args.work_root)))
