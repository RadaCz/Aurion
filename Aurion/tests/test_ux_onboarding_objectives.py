from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.client_writer import write_command


def _load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _write(p: Path, obj: dict) -> None:
    p.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def test_ux_onboarding_and_objectives_progress_and_daily_reset(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=200)

    # Enable UX onboarding/objectives via workdir-local gate (baseline-safe by default).
    (wd / "ux_config.json").write_text(
        json.dumps(
            {
                "schema": "ux_config_v1",
                "enable": {"onboarding_objectives": True},
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )

    # Make day boundary short for the test.
    world = _load(wd / "world.json")
    params = world.get("params") if isinstance(world.get("params"), dict) else {}
    if not isinstance(params, dict):
        params = {}
    params["day_length_ticks"] = 5
    world["params"] = params
    _write(wd / "world.json", world)

    # Register p1
    write_command(
        str(wd),
        player_id="p1",
        command_type="REGISTER",
        payload={"nickname": "P1", "village_name": "V1", "x": 0, "y": 0},
        client_request_id="reg1",
    )
    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

    villages = _load(wd / "villages.json")
    vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
    # Find p1 village deterministically
    p1_vid = None
    for vid, vv in sorted(vmap.items(), key=lambda kv: kv[0]):
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == "p1":
            p1_vid = str(vid)
            break
    assert p1_vid is not None

    # Satisfy onboarding building+troops requirements.
    vmap[p1_vid].setdefault("buildings", {})
    vmap[p1_vid]["buildings"]["crop_field"] = 1
    vmap[p1_vid].setdefault("troops", {})
    vmap[p1_vid]["troops"]["militia"] = 5
    villages["villages"] = vmap
    _write(wd / "villages.json", villages)

    # Satisfy stats-based steps.
    world = _load(wd / "world.json")
    st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    if not isinstance(st, dict):
        st = {}
    pp = st.get("per_player") if isinstance(st.get("per_player"), dict) else {}
    if not isinstance(pp, dict):
        pp = {}
    pp["p1"] = {
        "expeditions_resolved": 1,
        "market_trades": 1,
    }
    st["per_player"] = pp
    world["stats"] = st
    _write(wd / "world.json", world)

    # Flag starvation tutorial as seen.
    players = _load(wd / "players.json")
    pmap = players.get("players") if isinstance(players.get("players"), dict) else {}
    assert isinstance(pmap, dict)
    p1 = pmap.get("p1")
    assert isinstance(p1, dict)
    flags = p1.get("ux_flags") if isinstance(p1.get("ux_flags"), dict) else {}
    if not isinstance(flags, dict):
        flags = {}
    flags["starvation_seen"] = True
    p1["ux_flags"] = flags
    pmap["p1"] = p1
    players["players"] = pmap
    _write(wd / "players.json", players)

    # Tick once to compute onboarding/objectives state
    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

    players = _load(wd / "players.json")
    p1 = players["players"]["p1"]
    ux = p1.get("ux")
    assert isinstance(ux, dict)
    ob = ux.get("onboarding")
    assert isinstance(ob, dict)
    assert int(ob.get("step_index", 0) or 0) >= 6

    obj_state = ux.get("objectives")
    assert isinstance(obj_state, dict)
    daily = obj_state.get("daily")
    assert isinstance(daily, dict)
    assert daily.get("daily_expedition", {}).get("done") is True
    assert daily.get("daily_trade", {}).get("done") is True

    # Force day boundary: set tick to next day, reset per_player metrics and ensure daily resets to not-done.
    world = _load(wd / "world.json")
    world["tick"] = 6  # day_idx changes when day_length_ticks=5
    st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
    pp = st.get("per_player") if isinstance(st.get("per_player"), dict) else {}
    pp["p1"]["expeditions_resolved"] = 0
    pp["p1"]["market_trades"] = 0
    st["per_player"] = pp
    world["stats"] = st
    _write(wd / "world.json", world)

    run_tick(str(wd), contract_path="game/CANON_GAME_CORE.md")

    players = _load(wd / "players.json")
    p1 = players["players"]["p1"]
    ux = p1.get("ux")
    obj_state = ux.get("objectives") if isinstance(ux, dict) else None
    assert isinstance(obj_state, dict)
    daily = obj_state.get("daily")
    assert isinstance(daily, dict)
    assert daily.get("daily_expedition", {}).get("done") is False
    assert daily.get("daily_trade", {}).get("done") is False
