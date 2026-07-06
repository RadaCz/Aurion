from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick


def _append_jsonl(p: Path, obj: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


def test_all_economic_cmds_require_tx_id(tmp_path: Path) -> None:
    wd = str(tmp_path)
    init_workdir(wd)
    (Path(wd) / "world_config.json").write_text(json.dumps({"require_tx_id_for_econ": True}), encoding="utf-8")
    # seed player/village
    players = {"schema": "players_v0", "schema_version": 1, "players": {"p1": {"village_id": "v1"}}}
    villages = {"schema": "villages_v0", "schema_version": 1, "villages": {"v1": {"owner_id": "p1", "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}, "buildings": {}}}}
    Path(wd, "players.json").write_text(json.dumps(players, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    Path(wd, "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    cmd = {"id": "c1", "type": "VILLAGE_BUILD_START", "player_id": "p1", "payload": {"village_id": "v1", "building": "farm"}, "tick": 0}
    _append_jsonl(Path(wd) / "commands.jsonl", cmd)
    run_tick(wd, contract_path="game/CANON_GAME_CORE.md")
    evs = Path(wd) / "events.jsonl"
    assert "missing_client_tx_id" in evs.read_text(encoding="utf-8")
