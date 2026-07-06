from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json, http_text


pytestmark = [pytest.mark.slow_io, pytest.mark.api]


def _register_player(*, port: int, player_id: str, x: int, y: int, client_request_id: str) -> None:
    st, _obj, _hdrs = http_json(
        "127.0.0.1",
        port,
        "POST",
        "/api/game/register",
        body={
            "player_id": player_id,
            "nickname": player_id,
            "village_name": f"V_{player_id}",
            "x": int(x),
            "y": int(y),
            "client_request_id": client_request_id,
        },
    )
    assert st == 202


def _find_village_id_by_owner(*, workdir: Path, owner_id: str) -> str:
    villages = json.loads((workdir / "villages.json").read_text(encoding="utf-8"))
    vmap = villages.get("villages")
    assert isinstance(vmap, dict)
    vids = [k for k, v in vmap.items() if isinstance(v, dict) and str(v.get("owner_id") or "") == str(owner_id)]
    assert vids
    return str(sorted(vids)[0])


def _set_troops(*, workdir: Path, owner_id: str, troops: dict[str, int]) -> None:
    villages_path = workdir / "villages.json"
    villages = json.loads(villages_path.read_text(encoding="utf-8"))
    vmap = villages.get("villages")
    assert isinstance(vmap, dict)
    vid = _find_village_id_by_owner(workdir=workdir, owner_id=owner_id)
    v = vmap.get(vid)
    assert isinstance(v, dict)
    v["troops"] = {str(k): int(troops[k]) for k in sorted(troops.keys())}
    villages_path.write_text(json.dumps(villages, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def test_ui_play_gate_api_evidence_v1(tmp_path: Path, monkeypatch) -> None:
    """UI gate (API-level): single-origin index serves, and battle evidence is readable via report+replay endpoints.

    This is intentionally NOT a browser test.
    It proves that:
      - / serves index.html without external font dependencies
      - after a battle, tile_explain exposes last_result with report URL and replay URL
      - report endpoint returns JSON
      - replay viewer endpoint returns replay_view_v1 and exists=True
    """

    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    repo_root = Path(__file__).resolve().parents[1]
    web_root = repo_root / "aurion_web"

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=60)
    contract = str(repo_root / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd), web_root=str(web_root)) as (_httpd, port):
        # Single-origin game launcher must serve and must not depend on external fonts.
        s0, html, _hdrs = http_text("127.0.0.1", port, "GET", "/game/index.html")
        assert s0 == 200
        assert "<html" in html.lower()
        assert "fonts.googleapis.com" not in html.lower()
        # Launcher must include the guest start button + beta/start call hint.
        assert "btn_guest" in html
        assert "/api/game/beta/start" in html

        _register_player(port=port, player_id="atk", x=0, y=0, client_request_id="r_atk")
        _register_player(port=port, player_id="def", x=2, y=0, client_request_id="r_def")

    # Materialize world/villages.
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
        "tactics_attacker": "AGGRESSIVE_PUSH",
        "tactics_defender": "FORTIFY_DELAY",
    }

    with start_game_api_server(workdir=str(wd), web_root=str(web_root)) as (_httpd, port):
        st1, obj1, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={"player_id": "atk", "type": "BATTLE_START", "payload": payload, "client_request_id": "tx_battle_ui_gate"},
        )
        assert st1 == 200
        assert isinstance(obj1, dict)
        assert obj1.get("status") == "ok"

    # Resolve battle.
    for _ in range(25):
        run_tick(str(wd), contract_path=contract)

    with start_game_api_server(workdir=str(wd), web_root=str(web_root)) as (_httpd, port):
        st2, d, _hdrs = http_json(
            "127.0.0.1",
            port,
            "GET",
            "/api/game/map/tile_explain?player_id=atk&x=0&y=0",
        )
        assert st2 == 200
        assert isinstance(d, dict)
        panel = ((d.get("village_state_hint") or {}).get("village_panel"))
        assert isinstance(panel, dict)
        secs = panel.get("sections")
        assert isinstance(secs, list)
        na = [s for s in secs if isinstance(s, dict) and str(s.get("kind") or "") == "next_action"][0]
        lr = na.get("last_result")
        assert isinstance(lr, dict)
        report_id = str(lr.get("report_id") or "")
        assert report_id
        report_url = str(lr.get("url") or "")
        assert report_url == "/api/game/reports/" + report_id

        replay_url = str(lr.get("replay_url") or "")
        assert replay_url.startswith("/api/game/replay/")
        replay_id = replay_url[len("/api/game/replay/") :]
        assert replay_id

        # Report endpoint: must return JSON.
        st3, rep, _hdrs = http_json("127.0.0.1", port, "GET", report_url + "?player_id=atk")
        assert st3 == 200
        assert isinstance(rep, dict)
        assert str(rep.get("schema") or "") == "battle_report_v1"

        # Replay viewer endpoint: must return replay_view_v1 and exists=True.
        st4, rv, _hdrs = http_json("127.0.0.1", port, "GET", "/api/game/replay/" + replay_id + "?player_id=atk")
        assert st4 == 200
        assert isinstance(rv, dict)
        assert rv.get("schema") == "replay_view_v1"
        assert rv.get("exists") is True
