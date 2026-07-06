from __future__ import annotations

import json
import tempfile
from pathlib import Path
import os

from game.mvp.tick_runner import init_workdir, run_tick
from tests.test_pvp_attack_creates_report_and_replay_link_v1 import (
    _find_village_id_by_owner,
    _register_player,
    _set_troops,
    _start_battle_command,
    _resolve_and_get_battle_report,
)
from tests._helpers.game_api_server import start_game_api_server


def _setup_and_run_battle(tmp_path: Path) -> tuple[dict, dict]:
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=50)
    repo_root = Path(__file__).parent.parent
    contract = str(repo_root / "game" / "contracts" / "game_contract_v0.json")

    os.environ["AURION_REQUIRE_TG_INITDATA"] = "0"
    os.environ["AURION_DEV_ALLOW_NO_AUTH"] = "1"

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="atk", x=0, y=0, client_request_id="r_atk")
        _register_player(port=port, player_id="def", x=2, y=0, client_request_id="r_def")

    run_tick(str(wd), contract_path=contract)
    _set_troops(workdir=wd, owner_id="atk", troops={"militia": 5})
    _set_troops(workdir=wd, owner_id="def", troops={"militia": 3})

    from_vid = _find_village_id_by_owner(workdir=wd, owner_id="atk")
    to_vid = _find_village_id_by_owner(workdir=wd, owner_id="def")
    payload = {
        "from_village_id": from_vid,
        "to_village_id": to_vid,
        "troops": {"militia": 2},
        "mode": "ATTACK",
        "intent": "battle",
    }
    _start_battle_command(workdir=wd, payload=payload)
    rep = _resolve_and_get_battle_report(workdir=wd, contract=contract)

    players = json.loads((wd / "players.json").read_text(encoding="utf-8"))
    return rep, players


def test_pvp_rating_changes_deterministically_v1() -> None:
    with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
        rep1, players1 = _setup_and_run_battle(Path(d1))
        rep2, players2 = _setup_and_run_battle(Path(d2))

        # Determinism: rating deltas and resulting ratings must match on clean workdirs.
        assert rep1.get("rating_delta") == rep2.get("rating_delta")
        assert rep1.get("ratings_after") == rep2.get("ratings_after")
        assert players1.get("players") == players2.get("players")
