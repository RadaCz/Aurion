import os
import json
from pathlib import Path

import pytest
pytestmark = [pytest.mark.slow_io, pytest.mark.api]

from tests._helpers.http_client import http_json_url

def _write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")

def _post_json(url: str, body: dict) -> tuple[int, dict]:
    st, obj, _hdrs = http_json_url(url, "POST", body=body, timeout_seconds=3, max_attempts=50)
    if isinstance(obj, dict):
        return int(st), obj
    return int(st), {"raw": str(obj)}

def test_pvp_protected_blocks_attack(tmp_path: Path):
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from clients.game_api import service as svc

    wd = tmp_path / "wd"
    wd.mkdir()
    _write(wd / "world.json", {"schema": "world_v0", "tick": 100, "params": {"resource_cap": 1000}})
    _write(wd / "players.json", {"schema": "players_v0", "players": {
        "p_att": {"village_id": "v_a", "protection_until_tick": 0},
        "p_def": {"village_id": "v_d", "protection_until_tick": 6000},
    }})
    _write(wd / "villages.json", {"schema": "villages_v0", "villages": {
        "v_a": {"owner_id": "p_att", "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}, "troops": {"militia": 5}},
        "v_d": {"owner_id": "p_def", "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}, "troops": {"militia": 5}},
    }})

    server, port = svc._start_test_server(workdir=str(wd))
    try:
        base = f"http://127.0.0.1:{port}"
        body = {
            "player_id": "p_att",
            "client_request_id": "req1",
            "type": "ATTACK",
            "payload": {"from_village_id": "v_a", "to_village_id": "v_d", "troops": {"militia": 1}},
        }
        st, j = _post_json(base + "/api/game/command", body)
        assert st == 400
        assert j.get("error") == "pvp_protected"
    finally:
        server.shutdown(); server.server_close()

def test_pvp_allowed_when_both_unprotected(tmp_path: Path):
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from clients.game_api import service as svc

    wd = tmp_path / "wd2"
    wd.mkdir()
    _write(wd / "world.json", {"schema": "world_v0", "tick": 7000, "params": {"resource_cap": 1000}})
    _write(wd / "players.json", {"schema": "players_v0", "players": {
        "p_att": {"village_id": "v_a", "protection_until_tick": 10},
        "p_def": {"village_id": "v_d", "protection_until_tick": 10},
    }})
    _write(wd / "villages.json", {"schema": "villages_v0", "villages": {
        "v_a": {"owner_id": "p_att", "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}, "troops": {"militia": 5}},
        "v_d": {"owner_id": "p_def", "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}, "troops": {"militia": 5}},
    }})

    server, port = svc._start_test_server(workdir=str(wd))
    try:
        base = f"http://127.0.0.1:{port}"
        body = {
            "player_id": "p_att",
            "client_request_id": "req2",
            "type": "ATTACK",
            "payload": {"from_village_id": "v_a", "to_village_id": "v_d", "troops": {"militia": 1}},
        }
        st, j = _post_json(base + "/api/game/command", body)
        # not blocked by pvp_protected; could be 200 ok or 400 other validation, but must not be pvp_protected
        assert j.get("error") != "pvp_protected"
    finally:
        server.shutdown(); server.server_close()

def test_pvp_blocked_when_attacker_protected(tmp_path: Path):
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from clients.game_api import service as svc

    wd = tmp_path / "wd_att_prot"
    wd.mkdir()
    _write(wd / "world.json", {"schema": "world_v0", "tick": 7000, "params": {"resource_cap": 1000}})
    _write(wd / "players.json", {"schema": "players_v0", "players": {
        "p_att": {"village_id": "v_a", "protection_until_tick": 999999},
        "p_def": {"village_id": "v_d", "protection_until_tick": 10},
    }})
    _write(wd / "villages.json", {"schema": "villages_v0", "villages": {
        "v_a": {"owner_id": "p_att", "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}, "troops": {"militia": 5}},
        "v_d": {"owner_id": "p_def", "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}, "troops": {"militia": 5}},
    }})

    server, port = svc._start_test_server(workdir=str(wd))
    try:
        base = f"http://127.0.0.1:{port}"
        body = {
            "player_id": "p_att",
            "client_request_id": "req_att_prot",
            "type": "ATTACK",
            "payload": {"from_village_id": "v_a", "to_village_id": "v_d", "troops": {"militia": 1}},
        }
        st, j = _post_json(base + "/api/game/command", body)
        assert st == 400
        assert j.get("error") == "pvp_protected"
    finally:
        server.shutdown(); server.server_close()
