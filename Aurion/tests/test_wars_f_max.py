from __future__ import annotations

import json
import tempfile
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def test_wars_score_enabled_records_battle_into_active_war() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        wd = Path(tmpdir) / "wd"
        init_workdir(str(wd), seed=1, season_length_ticks=50)

        # enable scoring
        world = _read_json(wd / "world.json")
        world.setdefault("params", {})
        world["params"]["wars_score_enabled"] = True
        (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "A", "village_name": "A1", "x": 0, "y": 0}, client_request_id="r1")
        write_command(str(wd), player_id="p2", command_type="REGISTER", payload={"nickname": "B", "village_name": "B1", "x": 1, "y": 0}, client_request_id="r2")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

        write_command(str(wd), player_id="p1", command_type="WAR_DECLARE", payload={"defender_id": "p2", "goal": "raid_tribute"}, client_request_id="w1")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
        wars = _read_json(wd / "wars.json")
        war_id = next(iter((wars.get("wars") or {}).keys()))

        write_command(str(wd), player_id="p2", command_type="WAR_ACCEPT", payload={"war_id": war_id}, client_request_id="w2")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

        # Give troops and run a battle
        villages = _read_json(wd / "villages.json")
        vmap = villages.get("villages") or {}
        v1 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p1")
        v2 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p2")
        vmap[v1].setdefault("troops", {})
        vmap[v2].setdefault("troops", {})
        vmap[v1]["troops"]["militia"] = 10
        vmap[v2]["troops"]["militia"] = 5
        (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        write_command(str(wd), player_id="p1", command_type="ATTACK", payload={"from_village_id": v1, "to_village_id": v2, "troops": {"militia": 3}}, client_request_id="a1")
        # tick until resolve (travel_time_ticks default is 3)
        for _ in range(10):
            run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

        wars2 = _read_json(wd / "wars.json")
        w = wars2["wars"][war_id]
        sb = w.get("score_by_side")
        assert isinstance(sb, dict)
        # at least one side has score incremented by battle
        assert int(sb.get("attacker", 0) or 0) + int(sb.get("defender", 0) or 0) >= 1
        assert int(w.get("battles_total", 0) or 0) >= 1


def test_war_declared_timeout_auto_ends() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        wd = Path(tmpdir) / "wd"
        init_workdir(str(wd), seed=1, season_length_ticks=50)

        world = _read_json(wd / "world.json")
        world.setdefault("params", {})
        world["params"]["war_declare_timeout_ticks"] = 2
        (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "A", "village_name": "A1", "x": 0, "y": 0}, client_request_id="r1")
        write_command(str(wd), player_id="p2", command_type="REGISTER", payload={"nickname": "B", "village_name": "B1", "x": 1, "y": 0}, client_request_id="r2")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

        write_command(str(wd), player_id="p1", command_type="WAR_DECLARE", payload={"defender_id": "p2", "goal": "break_wall"}, client_request_id="w1")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

        wars = _read_json(wd / "wars.json")
        war_id = next(iter((wars.get("wars") or {}).keys()))

        # advance 3 ticks so timeout triggers in maintenance
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

        wars2 = _read_json(wd / "wars.json")
        w = wars2["wars"][war_id]
        assert w.get("status") == "ended"
        assert w.get("end_reason") == "declare_timeout"


def test_wars_enforce_attacks_blocks_pvp_without_active_war() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        wd = Path(tmpdir) / "wd"
        init_workdir(str(wd), seed=1, season_length_ticks=50)

        world = _read_json(wd / "world.json")
        world.setdefault("params", {})
        world["params"]["wars_enforce_attacks"] = True
        (wd / "world.json").write_text(json.dumps(world, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        write_command(str(wd), player_id="p1", command_type="REGISTER", payload={"nickname": "A", "village_name": "A1", "x": 0, "y": 0}, client_request_id="r1")
        write_command(str(wd), player_id="p2", command_type="REGISTER", payload={"nickname": "B", "village_name": "B1", "x": 1, "y": 0}, client_request_id="r2")
        run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

        villages = _read_json(wd / "villages.json")
        vmap = villages.get("villages") or {}
        v1 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p1")
        v2 = next(vid for vid, v in vmap.items() if isinstance(v, dict) and v.get("owner_id") == "p2")
        vmap[v1].setdefault("troops", {})
        vmap[v2].setdefault("troops", {})
        vmap[v1]["troops"]["militia"] = 10
        vmap[v2]["troops"]["militia"] = 5
        (wd / "villages.json").write_text(json.dumps(villages, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        write_command(str(wd), player_id="p1", command_type="ATTACK", payload={"from_village_id": v1, "to_village_id": v2, "troops": {"militia": 3}}, client_request_id="a1")
        res = run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")
        assert isinstance(res, dict)

        audit = _read_json(wd / "audit.json")
        cmds = audit.get("commands_applied") if isinstance(audit, dict) else None
        assert isinstance(cmds, list) and cmds
        last = cmds[-1] if isinstance(cmds[-1], dict) else {}
        r = last.get("result") if isinstance(last, dict) else None
        if not isinstance(r, dict):
            r = {}
        assert str(r.get("reason") or "") == "war_required_for_pvp_attack"
        assert bool(r.get("rejected")) is True


