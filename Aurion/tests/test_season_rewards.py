from __future__ import annotations

import json
from pathlib import Path

from game.mvp.season_v1 import apply_season_rewards
from game.mvp.tick_runner import init_workdir


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_season_rewards_written_once(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=5)
    from game.mvp.demo_seed import seed_demo
    seed_demo(str(wd))
    season_rules = json.loads((wd / "season_ruleset.json").read_text(encoding="utf-8"))
    season_rules["reward_params"] = [{"id": "winner_gold", "target": "winner", "amount": {"gold": 10}}]
    _write(wd / "season_ruleset.json", season_rules)

    state = json.loads((wd / "season_state.json").read_text(encoding="utf-8"))
    state["winners"] = [{"player_id": "tg_1", "score": 10}]
    _write(wd / "season_state.json", state)

    r1 = apply_season_rewards(str(wd))
    r2 = apply_season_rewards(str(wd))
    assert r1.get("applied") == 1
    assert r2.get("applied") == 0

    ledger = (wd / "wallet_ledger.jsonl").read_text(encoding="utf-8")
    assert "season_reward" in ledger


def test_rewards_require_verified_winner(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=5)
    from game.mvp.demo_seed import seed_demo
    seed_demo(str(wd))
    season_rules = json.loads((wd / "season_ruleset.json").read_text(encoding="utf-8"))
    season_rules["reward_params"] = [{"id": "winner_gold", "target": "winner", "amount": {"gold": 10}}]
    _write(wd / "season_ruleset.json", season_rules)
    r = apply_season_rewards(str(wd))
    assert r.get("applied") == 0
    assert not (wd / "wallet_ledger.jsonl").exists()
