from __future__ import annotations

import json
from pathlib import Path


def _w(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_alliance_spend_command_debits_treasury_and_credits_member_village(tmp_path: Path) -> None:
    """Alliance spend is SSOT: debit treasury, credit recipient village, deterministic + fail-closed."""
    wd = tmp_path
    # Minimal world state.
    _w(
        wd / "world.json",
        {
            "schema": "world_v0",
            "seed": "1",
            "tick": 0,
            "cursors": {},
            "epoch_ruleset_id": "world_v1",
            "params": {"ticks_per_day": 120},
            "season": {"length_ticks": 120, "start_tick": 0, "season_id": "S1", "length_days": 1},
        },
    )
    _w(
        wd / "players.json",
        {
            "schema": "players_v0",
            "players": {
                "p_spender": {"name": "spender", "created_tick": 0, "processed_requests": [], "status": "ACTIVE"},
                "p_rec": {"name": "rec", "created_tick": 0, "processed_requests": [], "status": "ACTIVE"},
            },
        },
    )
    _w(
        wd / "villages.json",
        {
            "schema": "villages_v0",
            "villages": {
                "v_sp": {"owner_id": "p_spender", "x": 0, "y": 0, "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0}, "buildings": {}, "troops": {}, "build_queue": [], "train_queue": []},
                "v_rec": {"owner_id": "p_rec", "x": 1, "y": 0, "resources": {"wood": 0, "clay": 0, "iron": 0, "food": 0}, "buildings": {}, "troops": {}, "build_queue": [], "train_queue": []},
            },
        },
    )
    _w(
        wd / "alliances.json",
        {
            "schema": "alliances_v0",
            "alliances": {
                "A": {
                    "tag": "A",
                    "name": "A",
                    "members": ["p_spender", "p_rec"],
                    "treasury": {"wood": 100},
                    "treasury_journal": {},
                    "invites": {},
                }
            },
            "member_of": {"p_spender": "A", "p_rec": "A"},
            "roles": {"A": {"p_spender": "leader", "p_rec": "member"}},
        },
    )

    from game.mvp.tick_runner import apply_command

    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    players = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))

    events: list[dict] = []
    cmd = {
        "schema": "command_v0",
        "id": "cmd_spend_1",
        "tick": 0,
        "player_id": "p_spender",
        "type": "ALLIANCE_SPEND",
        "payload": {"to_player_id": "p_rec", "amount": {"wood": 25}, "memo": "test"},
    }
    out = apply_command(world, players, villages, cmd, 0, events, rs_params=None, workdir=str(wd))
    assert out.get("applied") is True

    # Treasury debited.
    adoc = json.loads((wd / "alliances.json").read_text(encoding="utf-8"))
    assert int(adoc["alliances"]["A"]["treasury"]["wood"]) == 75

    # Recipient village credited.
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    assert int(vdoc["villages"]["v_rec"]["resources"]["wood"]) == 25
