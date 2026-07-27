from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _register_player(*, port: int, player_id: str, x: int, y: int, client_request_id: str) -> None:
    st, _, _hdrs = http_json(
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


def _get_tile_explain(*, port: int, player_id: str, x: int, y: int):
    st, data, _hdrs = http_json(
        "127.0.0.1",
        port,
        "GET",
        f"/api/game/map/tile_explain?player_id={player_id}&x={int(x)}&y={int(y)}",
    )
    assert st == 200
    assert isinstance(data, dict)
    return data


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


def _run_ticks(*, workdir: Path, contract: str, n: int) -> None:
    for _ in range(int(n)):
        run_tick(str(workdir), contract_path=contract)


def _setup_two_players_for_battle(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    repo_root = Path(__file__).parent.parent
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=50)

    # PvP attacks are enabled by default in contract tests; keep world.json unchanged.
    contract = str(repo_root / "game" / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _register_player(port=port, player_id="atk", x=0, y=0, client_request_id="r_atk")
        _register_player(port=port, player_id="def", x=2, y=0, client_request_id="r_def")

    # Materialize world/villages.
    run_tick(str(wd), contract_path=contract)
    _set_troops(workdir=wd, owner_id="atk", troops={"militia": 5})
    _set_troops(workdir=wd, owner_id="def", troops={"militia": 3})
    return wd, contract


def _start_battle_command(*, workdir: Path, payload: dict) -> None:
    with start_game_api_server(workdir=str(workdir)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/command",
            body={"player_id": "atk", "type": "BATTLE_START", "payload": payload, "client_request_id": "tx_battle_1"},
        )
        assert st == 200
        assert isinstance(obj, dict)
        assert obj.get("status") == "ok"


def _resolve_and_get_battle_report(*, workdir: Path, contract: str) -> dict:
    _run_ticks(workdir=workdir, contract=contract, n=20)
    reports_dir = workdir / "reports"
    assert reports_dir.exists()
    files = sorted([p for p in reports_dir.iterdir() if p.is_file() and p.suffix == ".json"], key=lambda p: p.name)
    battle_reports = []
    for p in files:
        obj = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(obj, dict) and str(obj.get("schema") or "") == "battle_report_v1":
            obj["report_id"] = p.name
            obj["__path"] = p
            battle_reports.append(obj)
    assert battle_reports
    # The player's OWN attack (atk -> def) is what the recent-reports panel + last_result surface.
    # A won raid raises the attacker's threat, so an NPC threat-retaliation strike resolves at a LATER
    # tick and writes its own battle_report; a plain newest-by-tick pick would grab that NPC counter
    # instead of the player's raid. Select the player's own, non-retaliation attack.
    own_attacks = [
        r for r in battle_reports
        if str(r.get("attacker_id") or "") == "atk" and not bool(r.get("retaliation"))
    ]
    candidates = own_attacks or battle_reports
    # Deterministic pick: newest by tick then report_id.
    battle_reports_sorted = sorted(
        candidates,
        key=lambda r: (-int(r.get("tick") or 0), str((r.get("__path") or Path("x")).name)),
    )
    return dict(battle_reports_sorted[0])


def test_pvp_attack_creates_report_and_replay_link_v1(tmp_path, monkeypatch) -> None:
    wd, contract = _setup_two_players_for_battle(tmp_path, monkeypatch)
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
    _start_battle_command(workdir=wd, payload=payload)
    rep = _resolve_and_get_battle_report(workdir=wd, contract=contract)

    rr = rep.get("replay_ref")
    assert isinstance(rr, dict)
    assert isinstance(rr.get("path"), str) and str(rr.get("path") or "")
    assert isinstance(rr.get("sha256"), str) and str(rr.get("sha256") or "")

    replay_path = wd / str(rr.get("path") or "")
    assert replay_path.exists() and replay_path.is_file()


def test_pvp_recent_reports_contains_battle_report_v1(tmp_path, monkeypatch) -> None:
    wd, contract = _setup_two_players_for_battle(tmp_path, monkeypatch)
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
    _start_battle_command(workdir=wd, payload=payload)
    rep = _resolve_and_get_battle_report(workdir=wd, contract=contract)
    report_id = str(rep.get("report_id") or "")
    assert report_id

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        d = _get_tile_explain(port=port, player_id="atk", x=0, y=0)
        panel = ((d.get("village_state_hint") or {}).get("village_panel"))
        assert isinstance(panel, dict)
        secs = panel.get("sections")
        assert isinstance(secs, list)
        rr = [s for s in secs if isinstance(s, dict) and str(s.get("kind") or "") == "recent_reports"][0]
        items = rr.get("items")
        assert isinstance(items, list)
        rids = [str(it.get("report_id") or "") for it in items if isinstance(it, dict)]
        assert report_id in rids


def test_pvp_last_result_is_set_v1(tmp_path, monkeypatch) -> None:
    wd, contract = _setup_two_players_for_battle(tmp_path, monkeypatch)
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
    _start_battle_command(workdir=wd, payload=payload)
    rep = _resolve_and_get_battle_report(workdir=wd, contract=contract)
    report_id = str(rep.get("report_id") or "")
    assert report_id

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        d = _get_tile_explain(port=port, player_id="atk", x=0, y=0)
        panel = ((d.get("village_state_hint") or {}).get("village_panel"))
        assert isinstance(panel, dict)
        secs = panel.get("sections")
        assert isinstance(secs, list)
        na = [s for s in secs if isinstance(s, dict) and str(s.get("kind") or "") == "next_action"][0]
        lr = na.get("last_result")
        assert isinstance(lr, dict)
        assert str(lr.get("report_id") or "") == report_id
        assert str(lr.get("url") or "") == "/api/game/reports/" + report_id
