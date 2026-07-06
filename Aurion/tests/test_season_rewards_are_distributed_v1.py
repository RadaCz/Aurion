from __future__ import annotations

import json
from pathlib import Path

from game.mvp.season_v1 import apply_season_rewards
from game.mvp.tick_runner import init_workdir


def _write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def test_season_rewards_are_distributed_v1(tmp_path: Path) -> None:
    wd = tmp_path / "wd"
    init_workdir(str(wd), seed=1, season_length_ticks=5)

    # Create 12 players + villages with deterministic scores.
    # Use score_bonus to deterministically force a strict ranking (p0 best).
    players = {f"p{i}": {"nickname": f"p{i}", "score_bonus": 120 - i} for i in range(12)}
    _write_json(wd / "players.json", {"schema": "players_v0", "players": players})

    villages = {}
    for i in range(12):
        pid = f"p{i}"
        vid = f"v{i:02d}"
        # Score proxy: sum(resources) + 10*troops_sum.
        # Make p0 strongest.
        base = 1000 - i * 10
        villages[vid] = {
            "owner_id": pid,
            "x": i,
            "y": 0,
            "resources": {"wood": base, "clay": base, "iron": base, "food": base},
            "troops": {"militia": 1 + (11 - i)},
            "warehouse_cap": 1500,
            "food_cap": 1500,
        }
    _write_json(wd / "villages.json", {"schema": "villages_v0", "villages": villages})

    # Enable rewards by providing a verified winner.
    state = json.loads((wd / "season_state.json").read_text(encoding="utf-8"))
    state["end_tick"] = 5
    state["winners"] = [{"player_id": "p0", "score": 123}]
    _write_json(wd / "season_state.json", state)

    r = apply_season_rewards(str(wd))
    assert bool(r.get("ok")) is True

    items_path = wd / "items.json"
    assert items_path.exists() and items_path.is_file()
    items = json.loads(items_path.read_text(encoding="utf-8"))
    pmap = items.get("players")
    assert isinstance(pmap, dict)

    season_id = str(state.get("season_id") or "S1")
    badge_id = f"badge/season_top10/{season_id}"
    token_id = f"token/season_top3_blueprint/{season_id}"
    part_id = f"shard/season_participation/{season_id}"

    # Everyone gets participation shard.
    for i in range(12):
        pid = f"p{i}"
        st = pmap.get(pid)
        assert isinstance(st, dict)
        fung = st.get("fungible")
        assert isinstance(fung, dict)
        assert int(fung.get(part_id) or 0) == 1

    # Top10 gets badge.
    for i in range(10):
        pid = f"p{i}"
        st = pmap.get(pid)
        assert isinstance(st, dict)
        fung = st.get("fungible")
        assert isinstance(fung, dict)
        assert int(fung.get(badge_id) or 0) == 1

    # Bottom 2 do not get top10 badge.
    for i in range(10, 12):
        pid = f"p{i}"
        st = pmap.get(pid)
        assert isinstance(st, dict)
        fung = st.get("fungible")
        assert isinstance(fung, dict)
        assert int(fung.get(badge_id) or 0) == 0

    # Top3 gets blueprint token.
    for i in range(3):
        pid = f"p{i}"
        st = pmap.get(pid)
        assert isinstance(st, dict)
        fung = st.get("fungible")
        assert isinstance(fung, dict)
        assert int(fung.get(token_id) or 0) == 1
