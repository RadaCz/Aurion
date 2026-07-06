from __future__ import annotations

import json
from pathlib import Path


def test_gear_economy_pacing_gate_can_fail_v1(tmp_path: Path) -> None:
    from tools.game_gear_economy_pacing_report import export_game_gear_economy_pacing_report

    repo_root = Path(__file__).resolve().parents[1]

    # Tight contract that makes the baseline scenario impossible to pass.
    contract = {
        "schema": "game_gear_pacing_contract_v1",
        "window_ticks": 120,
        "targets": {
            "hero_dungeon_items_min": 0,
            "hero_dungeon_items_max": 0,
            "hero_salvages_min": 0,
            "hero_salvages_max": 0,
            "shard_recipe_crafts_min": 0,
            "shard_recipe_crafts_max": 0,
            "rarity_distribution_min": {
                "common": 0,
                "uncommon": 0,
                "rare": 0,
                "epic": 0,
                "legendary": 0,
                "mythic": 0,
            },
            "rarity_distribution_max": {
                "common": 0,
                "uncommon": 0,
                "rare": 0,
                "epic": 0,
                "legendary": 0,
                "mythic": 0,
            },
        },
    }

    cpath = tmp_path / "tight_contract.json"
    cpath.write_text(json.dumps(contract, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    work_root = tmp_path / "w"
    work_root.mkdir(parents=True, exist_ok=True)

    export_game_gear_economy_pacing_report(repo_root=repo_root, work_root=work_root, seed=1, pacing_contract_path=cpath)

    out = work_root / "reports" / "game_gear_economy_pacing_report.json"
    obj = json.loads(out.read_text(encoding="utf-8"))
    assert str(obj.get("schema") or "") == "game_gear_economy_pacing_report_v1"
    assert obj.get("scenario_completed") is True
    assert obj.get("ok") is False
    violations = obj.get("violations")
    assert isinstance(violations, list)
    assert any(isinstance(v, dict) and str(v.get("code") or "").startswith("pacing_gate") for v in violations)
