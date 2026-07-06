from __future__ import annotations
import pytest

pytestmark = [pytest.mark.gate]

import json
import sys
from pathlib import Path

def _write_json(p: Path, obj: object) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")

def test_release_gate_main_world_requires_knobs(tmp_path: Path) -> None:
    # Minimal workdir with a main_world config that is missing required knobs.
    wd = tmp_path
    _write_json(
        wd / "world_config.json",
        {
            "schema": "world_config_v1",
            "profile": "main_world",
            "dao": {
                "production_mode": True,
                "enforce_constitution": True,
                "enforce_delay_window": True,
                "require_next_season": True,
                "enact_delay_ticks": 300,
            },
            "pve": {
                "dd_mode": True,
                "require_dungeon_key": True,
                "hero_lock_enabled": True,
                "dungeon_rewards_use_items": True,
                "injury_ticks": 5,
            },
            "conflict": {
                "stagnation": {"enabled": True},
                "region_tax": {"enabled": True},
                "upkeep": {"enabled": True},
            },
            "wallet": {"sink_accounts": ["sink"], "allow_negative": False},
            "item_market": {"max_trades_per_pair_per_day": 20},
        },
    )

    # Make it fail by disabling a required knob.
    cfg = json.loads((wd / "world_config.json").read_text(encoding="utf-8"))
    cfg["pve"]["dd_mode"] = False
    _write_json(wd / "world_config.json", cfg)

    from tools.release_gate import main as gate_main

    argv0 = list(sys.argv)
    try:
        sys.argv = ["release_gate", "--workdir", str(wd), "--ticks", "1"]
        rc = int(gate_main())
    finally:
        sys.argv = argv0

    assert rc == 3
