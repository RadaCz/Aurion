"""When the whole quest chain is finished, the rail must STILL report first_combat_done.

Regression: build_quest_rail's all_complete branch returned only
{schema, all_complete:True}, dropping first_combat_done. player_flow reads that field to hold
its anti-farm gate; without it, a player who finished the tutorial had the board regress to
"Send your first raid on an NPC camp" with first-timer copy — the game forgetting its own
progress. This drives the real build_quest_rail (no mocks): all quests claimed + one NPC win
in stats → all_complete, and the rail must carry first_combat_done=True.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run
from game.client_writer import write_command
from game.mvp.quests_v1 import build_quest_rail, compute_player_quests


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def _write(p: Path, doc: dict) -> None:
    p.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_all_complete_rail_carries_first_combat_done(tmp_path: Path) -> None:
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    write_command(str(wd), player_id="p1", command_type="FOUND_VILLAGE",
                  payload={"name": "P1"}, client_request_id="reg")
    run(str(wd), contract_path=_contract(), ticks=2)

    # Enumerate the live chain's quest ids and mark every one claimed → active becomes None
    # (all_complete). A real NPC win in stats makes the NPC_WINS quest 'done' so the derived
    # first_combat_done is faithfully True (not hardcoded).
    ql = "tutorial_vs1"
    qres = compute_player_quests(str(wd), player_id="p1", questline=ql)
    all_ids = [str(q.get("id")) for q in qres.get("quests", []) if isinstance(q, dict) and q.get("id")]
    assert any(
        str((q.get("complete_when") or {}).get("type") or "") == "NPC_WINS"
        for q in qres.get("quests", []) if isinstance(q, dict)
    ), "chain must contain a combat quest for this regression to be meaningful"

    players = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    pm = players.get("players") if isinstance(players.get("players"), dict) else {}
    prec = pm.get("p1") if isinstance(pm.get("p1"), dict) else {}
    prec["claimed_quests"] = all_ids
    pm["p1"] = prec
    players["players"] = pm
    _write(wd / "players.json", players)

    _write(wd / "player_stats.json", {"schema": "player_stats_v0", "players": {"p1": {"npc_tier1_wins": 1}}})

    rail = build_quest_rail(str(wd), player_id="p1", questline=ql)
    assert rail.get("all_complete") is True, f"expected all_complete rail, got {rail}"
    assert rail.get("first_combat_done") is True, (
        "finished chain must still report first_combat_done so player_flow does not regress "
        f"the board to 'send your first raid'; rail={rail}"
    )
