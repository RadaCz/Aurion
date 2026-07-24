"""status.threat must be present (#4a): the threat number the engine tracks (world.threat.by_player,
also served by /api/game/threat) was never in the status payload the play UI polls, and the play JS
never called /api/game/threat — so the player got NO persistent 'you are drawing attention' signal and
the retaliation only ever surfaced during its brief warning window (the 'invisible counterattack').

This guards that the status envelope carries a threat block whose level tracks the real threat value,
so the village view can show the defense beat BEFORE a strike is scheduled.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command
from game.mvp.status_cli import read_status_summary
from game.mvp.threat_retaliation_v1 import threat_summary, threat_level_label


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def _found(wd: Path):
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    write_command(str(wd), player_id="p1", command_type="FOUND_VILLAGE",
                  payload={"name": "P1"}, client_request_id="reg")
    run(str(wd), contract_path=_contract(), ticks=2)


def test_status_envelope_exposes_threat_block(tmp_path: Path):
    wd = tmp_path / "gw"
    _found(wd)

    s0 = read_status_summary(str(wd), player_id="p1")
    assert "threat" in s0, "status envelope must expose a threat block for the UI"
    th0 = s0["threat"]
    assert isinstance(th0, dict)
    # A fresh village has drawn no attention yet.
    assert int(th0["value"]) == 0
    assert th0["level"] == "CALM"
    assert th0["incoming"] is False
    assert int(th0["thresholds"]["wary"]) == 60 and int(th0["thresholds"]["danger"]) == 120


def test_status_threat_level_tracks_the_real_value(tmp_path: Path):
    wd = tmp_path / "gw"
    _found(wd)

    # Simulate accrued aggression: threat crosses the WARY (retaliation) line.
    wpath = wd / "world.json"
    w = json.loads(wpath.read_text(encoding="utf-8"))
    w.setdefault("threat", {}).setdefault("by_player", {})["p1"] = 70
    wpath.write_text(json.dumps(w), encoding="utf-8")

    s = read_status_summary(str(wd), player_id="p1")
    th = s["threat"]
    assert int(th["value"]) == 70, "threat block must report the real world.threat.by_player value"
    assert th["level"] == "WARY", "70 >= wary(60) < danger(120) is WARY"


def test_threat_block_can_patrol_gates_on_food():
    # #4b dead-CTA fix: can_patrol requires the strike be cancellable in TIME (can_cancel) AND the
    # player afford the PATROL (food >= PATROL_FOOD_COST). Otherwise the guided CTA is a dead click —
    # the PATROL command hard-rejects for missing food and the strike still lands.
    from game.mvp.status_cli import _threat_summary_block
    from game.mvp.defense_rules_v1 import PATROL_FOOD_COST

    travels = [{"mission": "retaliation", "eta_ticks": 5, "can_cancel": True, "cancel_deadline_tick": 8}]
    world = {"threat": {"by_player": {"p1": 80}}}
    rich = _threat_summary_block(world, "p1", travels, village_food=int(PATROL_FOOD_COST))
    poor = _threat_summary_block(world, "p1", travels, village_food=int(PATROL_FOOD_COST) - 1)
    assert rich["can_cancel"] is True and rich["can_patrol"] is True, "affordable + cancellable -> can_patrol True"
    assert poor["can_cancel"] is True and poor["can_patrol"] is False, "food < cost -> can_patrol False (no dead CTA)"


def test_threat_summary_helper_bands_are_pure_and_incoming_passthrough():
    # Pure helper: level bands + incoming/eta passthrough, no IO.
    assert threat_level_label(0, wary=60, danger=120) == "CALM"
    assert threat_level_label(60, wary=60, danger=120) == "WARY"
    assert threat_level_label(120, wary=60, danger=120) == "DANGER"
    world = {"threat": {"by_player": {"p1": 130}},
             "params": {"retaliation": {"retaliation_threshold": 60}}}
    blk = threat_summary(world, "p1", incoming=True, eta_ticks=9)
    assert blk["value"] == 130 and blk["level"] == "DANGER"
    assert blk["value_100"] == 100  # capped for a 0..100 meter
    assert blk["incoming"] is True and blk["eta_ticks"] == 9
