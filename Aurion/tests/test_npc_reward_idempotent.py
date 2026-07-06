from pathlib import Path
import json

from game.mvp.npc_loop import apply_npc_reward_if_needed


def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _mk_workdir(tmp_path: Path) -> str:
    wd = tmp_path / "wd"
    wd.mkdir()
    _write(wd / "world.json", {"schema": "world_v0", "tick": 200})
    _write(wd / "villages.json", {
        "schema": "villages_v0",
        "villages": {
            "v_npc": {"owner_id": "npc_001", "resources": {"wood": 200, "clay": 200, "iron": 120, "food": 120}, "troops": {"militia": 3, "archer": 0}},
            "v_p": {"owner_id": "p1", "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0}, "troops": {"militia": 2, "archer": 0}},
        }
    })
    _write(wd / "npc_state.json", {"schema": "npc_state_v0", "camps": {}, "applied_rewards": {}})
    _write(wd / "player_stats.json", {"schema": "player_stats_v0", "players": {}})
    return str(wd)


def test_npc_reward_idempotent(tmp_path: Path):
    wd = _mk_workdir(tmp_path)
    rep = {
        "schema": "battle_report_v1",
        "event_id": "ev1",
        "tick": 200,
        "attacker_id": "p1",
        "to": "v_npc",
        "winner": "ATTACKER",
        "loot": {"wood": 10, "clay": 5, "iron": 0, "food": 0},
    }

    r1 = apply_npc_reward_if_needed(wd, dict(rep))
    r2 = apply_npc_reward_if_needed(wd, dict(rep))

    # second call should not double-count loot
    stats = json.loads((Path(wd) / "player_stats.json").read_text(encoding="utf-8"))
    rec = stats.get("players", {}).get("p1", {})
    assert int(rec.get("total_loot") or 0) == 15

    npc = json.loads((Path(wd) / "npc_state.json").read_text(encoding="utf-8"))
    applied = npc.get("applied_rewards", {})
    assert "ev1" in applied

    # returned report includes npc meta
    assert r1.get("npc", {}).get("tier") == 1
    assert r2.get("npc", {}).get("tier") == 1
