from __future__ import annotations

import base64
import json
from pathlib import Path

from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _loads_b64(payload_b64: str) -> dict:
    raw = base64.b64decode(payload_b64.encode("ascii"))
    return json.loads(raw.decode("utf-8"))


def test_tile_explain_combat_tactics_includes_set_default_defense_variants_v1(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_UI_COMBAT_TACTICS", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(wd)
    seed_demo(wd)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=tg_1&x=0&y=0",
        )
        assert st == 200
        assert isinstance(obj, dict)

        ct = obj.get("combat_tactics")
        assert isinstance(ct, dict)
        assert ct.get("schema") == "tile_combat_tactics_v1"

        allowed_def = ct.get("allowed_defender")
        assert isinstance(allowed_def, list)
        allowed_def_s = [str(x) for x in allowed_def]
        assert len(allowed_def_s) >= 1

        vars_ = ct.get("set_default_defense_variants")
        assert isinstance(vars_, list)
        assert len(vars_) >= 2

        # First variant is always Clear.
        v0 = vars_[0]
        assert isinstance(v0, dict)
        assert v0.get("command_type") == "SET_DEFAULT_DEFENSE_TACTIC"
        assert v0.get("title") == "Clear"
        p0 = _loads_b64(str(v0.get("payload_b64") or ""))
        assert p0 == {"tactic": ""}

        # Next variants are from allowed_defender.
        for v in vars_[1:]:
            assert isinstance(v, dict)
            assert v.get("command_type") == "SET_DEFAULT_DEFENSE_TACTIC"
            title = str(v.get("title") or "")
            assert title in allowed_def_s
            pv = _loads_b64(str(v.get("payload_b64") or ""))
            assert pv == {"tactic": title}
