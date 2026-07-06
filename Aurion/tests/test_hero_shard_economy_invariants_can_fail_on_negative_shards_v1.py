from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from tools.game_hero_shard_economy_invariants import export_game_hero_shard_economy_invariants


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_hero_shard_economy_invariants_can_fail_on_negative_shards_v1(tmp_path: Path) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    contract = wd / "contract.json"
    contract.write_text("{}", encoding="utf-8")

    write_command(str(wd), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
    write_command(str(wd), "tg_1", "HERO_CREATE", {"class": "warrior"}, client_request_id="h0")
    run_tick(str(wd), contract_path=str(contract))

    heroes = _load_json(wd / "heroes.json")
    hero = next(x for x in (heroes.get("items") or []) if x.get("owner_id") == "tg_1")
    hero.setdefault("rarity_shards", {})
    hero["rarity_shards"]["uncommon_shard"] = -1
    (wd / "heroes.json").write_text(json.dumps(heroes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    repo_root = Path(__file__).resolve().parents[1]
    out_path = export_game_hero_shard_economy_invariants(repo_root=repo_root, work_root=wd)

    doc = _load_json(out_path)
    assert doc.get("schema") == "game_hero_shard_economy_invariants_v1"
    assert doc.get("ok") is False
    violations = doc.get("violations") or []
    assert any(v.get("code") == "negative_hero_shards" for v in violations)
