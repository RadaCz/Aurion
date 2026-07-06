from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
pytestmark = [pytest.mark.slow_io, pytest.mark.t1, pytest.mark.belief]

from tests._helpers.http_client import http_json_url

def _write_json(p: Path, obj: object) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")

def _get_json(url: str) -> tuple[int, dict]:
    st, obj, _hdrs = http_json_url(url, "GET", timeout_seconds=5, max_attempts=20)
    if isinstance(obj, dict):
        return int(st), obj
    return int(st), {"raw": str(obj)}

def _post_json(url: str, body: dict) -> tuple[int, dict]:
    st, obj, _hdrs = http_json_url(url, "POST", body=body, timeout_seconds=5, max_attempts=20)
    if isinstance(obj, dict):
        return int(st), obj
    return int(st), {"raw": str(obj)}

def test_belief_tutorial_has_human_text(tmp_path: Path) -> None:
    """Player-belief test: tutorial step must be human-readable."""
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from game.mvp.tick_runner import init_workdir
    from tools.enable_vertical_slice_v1 import enable_vs1
    from clients.game_api.service import _start_test_server

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=1, season_length_ticks=120)
    enable_vs1(str(wd))

    httpd, port = _start_test_server(str(wd))
    try:
        st, out = _get_json(f"http://127.0.0.1:{port}/api/game/tutorial?player_id=p1")
        assert st == 200
        assert out.get("schema") == "tutorial_v1"
        step = out.get("step") or {}
        # Belief: player sees clear next action + reason.
        assert isinstance(step.get("key"), str) and step.get("key")
        assert isinstance(step.get("title"), str) and len(step.get("title", "")) >= 3
        assert isinstance(step.get("text"), str) and len(step.get("text", "")) >= 20
    finally:
        httpd.shutdown()

def test_belief_pvp_protected_reject_explains_reason(tmp_path: Path) -> None:
    """Player-belief test: PvP protection reject must explain why and until when."""
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from clients.game_api import service as svc

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)

    _write_json(wd / "world.json", {"schema": "world_v0", "tick": 100, "params": {"resource_cap": 1000}})
    _write_json(
        wd / "players.json",
        {
            "schema": "players_v0",
            "players": {
                "p_att": {"village_id": "v_a", "protection_until_tick": 0},
                "p_def": {"village_id": "v_d", "protection_until_tick": 6000},
            },
        },
    )
    _write_json(
        wd / "villages.json",
        {
            "schema": "villages_v0",
            "villages": {
                "v_a": {"owner_id": "p_att", "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}, "troops": {"militia": 5}},
                "v_d": {"owner_id": "p_def", "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}, "troops": {"militia": 5}},
            },
        },
    )

    httpd, port = svc._start_test_server(workdir=str(wd))
    try:
        base = f"http://127.0.0.1:{port}"
        body = {
            "player_id": "p_att",
            "client_request_id": "req1",
            "type": "ATTACK",
            "payload": {"from_village_id": "v_a", "to_village_id": "v_d", "troops": {"militia": 1}},
        }
        st, out = _post_json(base + "/api/game/command", body)
        assert st == 400
        assert out.get("error") == "pvp_protected"
        # Belief: player sees timing context.
        assert isinstance(out.get("tick"), int)
        assert isinstance(out.get("protection_until_tick"), int)
        assert int(out.get("protection_until_tick")) > int(out.get("tick"))
    finally:
        httpd.shutdown()
        httpd.server_close()

def test_belief_npc_cooldown_reject_explains_until_tick(tmp_path: Path) -> None:
    """Player-belief test: hitting NPC camp on cooldown must show until_tick."""
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from clients.game_api import service as svc

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)

    _write_json(wd / "world.json", {"schema": "world_v0", "tick": 10, "params": {"resource_cap": 1000}})
    _write_json(wd / "players.json", {"schema": "players_v0", "players": {"p1": {"village_id": "v_a", "protection_until_tick": 0}}})
    _write_json(
        wd / "villages.json",
        {
            "schema": "villages_v0",
            "villages": {
                "v_a": {"owner_id": "p1", "resources": {"wood": 100, "clay": 100, "iron": 100, "food": 100}, "troops": {"militia": 5}},
                "v_npc": {"owner_id": "npc_camp_1", "resources": {"wood": 10, "clay": 10, "iron": 10, "food": 10}, "troops": {"militia": 1}},
            },
        },
    )
    _write_json(
        wd / "npc_state.json",
        {"schema": "npc_state_v0", "camps": {"v_npc": {"cooldown_until_tick": 99}}, "applied_rewards": {}},
    )

    httpd, port = svc._start_test_server(workdir=str(wd))
    try:
        base = f"http://127.0.0.1:{port}"
        body = {
            "player_id": "p1",
            "client_request_id": "req2",
            "type": "ATTACK",
            "payload": {"from_village_id": "v_a", "to_village_id": "v_npc", "troops": {"militia": 1}},
        }
        st, out = _post_json(base + "/api/game/command", body)
        assert st == 400
        assert out.get("error") == "npc_cooldown"
        assert int(out.get("cooldown_until_tick")) == 99
        assert int(out.get("tick")) == 10
    finally:
        httpd.shutdown()
        httpd.server_close()

def test_belief_reports_explain_is_readable(tmp_path: Path) -> None:
    """Player-belief test: explain endpoint returns a readable 'why' section."""
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from clients.game_api import service as svc

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)

    # Minimal world so service can start.
    _write_json(wd / "world.json", {"schema": "world_v0", "tick": 1})
    (wd / "ops" / "replay_explain").mkdir(parents=True, exist_ok=True)
    _write_json(
        wd / "ops" / "replay_explain" / "combat_e123.json",
        {
            "schema": "combat_explain_v1",
            "event_id": "e123",
            "why": [
                "Attacker sent 3 militia.",
                "Defender had wall level 1.",
                "Damage exceeded defender HP; attacker wins.",
            ],
            "inputs": {"attacker": {"troops": {"militia": 3}}, "defender": {"wall": 1}},
        },
    )

    httpd, port = svc._start_test_server(workdir=str(wd))
    try:
        st, out = _get_json(f"http://127.0.0.1:{port}/api/game/reports/explain?event_id=e123")
        assert st == 200
        assert out.get("schema") == "combat_explain_v1"
        why = out.get("why")
        assert isinstance(why, list) and len(why) >= 2
        assert all(isinstance(x, str) and x for x in why)
        assert isinstance(out.get("inputs"), dict)
    finally:
        httpd.shutdown()
        httpd.server_close()

def test_belief_dao_roundtrip_is_visible(tmp_path: Path) -> None:
    """Player-belief test: propose+vote+tally yields visible, inspectable state."""
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from clients.game_api import service as svc

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)
    _write_json(wd / "world.json", {"schema": "world_v0", "tick": 7})

    httpd, port = svc._start_test_server(workdir=str(wd))
    try:
        base = f"http://127.0.0.1:{port}"

        st, out = _post_json(
            base + "/api/game/dao/propose",
            {"player_id": "p1", "title": "Increase cap", "body": "Raise resource cap to 1200.", "kind": "params", "payload": {"resource_cap": 1200}},
        )
        assert st == 200 and out.get("ok") is True
        proposal = out.get("proposal") or {}
        proposal_id = str(proposal.get("proposal_id") or "")
        assert proposal_id

        st, out = _post_json(base + "/api/game/dao/vote", {"player_id": "p2", "proposal_id": proposal_id, "vote": "yes"})
        assert st == 200 and out.get("ok") is True

        st, out = _get_json(base + "/api/game/dao/tally")
        assert st == 200 and out.get("ok") is True
        props = out.get("proposals") or []
        assert any((p.get("proposal_id") == proposal_id) for p in props)
        # Belief: title/body survive roundtrip.
        p0 = [p for p in props if p.get("proposal_id") == proposal_id][0]
        assert "Increase cap" in str(p0.get("title"))
        assert "Raise resource cap" in str(p0.get("body"))
        assert isinstance(p0.get("votes"), dict)
    finally:
        httpd.shutdown()
        httpd.server_close()

def test_belief_health_endpoints_are_human_parseable(tmp_path: Path) -> None:
    """Player-belief test: health endpoints return schema + ok."""
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from clients.game_api import service as svc

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)
    _write_json(wd / "world.json", {"schema": "world_v0", "tick": 0})

    httpd, port = svc._start_test_server(workdir=str(wd))
    try:
        st, out = _get_json(f"http://127.0.0.1:{port}/api/health?v=1")
        assert st == 200
        assert out.get("ok") is True
        assert isinstance(out.get("service"), str) and out.get("service")
    finally:
        httpd.shutdown()
        httpd.server_close()

def test_belief_register_then_profile_is_coherent(tmp_path: Path) -> None:
    """Player-belief test: after register, profile returns same name/village."""
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from game.mvp.tick_runner import init_workdir
    from tools.enable_vertical_slice_v1 import enable_vs1
    from clients.game_api.service import _start_test_server

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=2, season_length_ticks=120)
    enable_vs1(str(wd))

    httpd, port = _start_test_server(str(wd))
    try:
        base = f"http://127.0.0.1:{port}"
        st, out = _post_json(base + "/api/game/register", {"player_id": "p1", "player_name": "Alice", "village_name": "Alpha"})
        assert st == 200 and out.get("ok") is True
        st, prof = _get_json(base + "/api/game/profile?player_id=p1")
        assert st == 200
        assert "Alice" in str(prof.get("name") or prof.get("player_name") or "")
        assert isinstance(prof.get("village_id"), str) and prof.get("village_id")
    finally:
        httpd.shutdown()

def test_belief_map_has_tiles_and_legible_payload(tmp_path: Path) -> None:
    """Player-belief test: map endpoint returns tiles list with coords and type."""
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from game.mvp.tick_runner import init_workdir
    from tools.enable_vertical_slice_v1 import enable_vs1
    from clients.game_api.service import _start_test_server

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=3, season_length_ticks=120)
    enable_vs1(str(wd))

    httpd, port = _start_test_server(str(wd))
    try:
        base = f"http://127.0.0.1:{port}"
        _post_json(base + "/api/game/register", {"player_id": "p1", "player_name": "Alice", "village_name": "Alpha"})
        st, out = _get_json(base + "/api/game/map?player_id=p1&cx=0&cy=0&r=5")
        assert st == 200
        assert isinstance(out.get("tiles"), list)
        tiles = out.get("tiles") or []
        assert len(tiles) > 0
        t0 = tiles[0]
        assert "x" in t0 and "y" in t0
        assert isinstance(t0.get("type"), str) and t0.get("type")
    finally:
        httpd.shutdown()

def test_belief_dungeons_endpoint_lists_tiers_and_keys(tmp_path: Path) -> None:
    """Player-belief test: dungeons list shows tier and required_key for tier3."""
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from game.mvp.tick_runner import init_workdir
    from tools.enable_vertical_slice_v1 import enable_vs1
    from clients.game_api.service import _start_test_server

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)
    init_workdir(str(wd), seed=4, season_length_ticks=120)
    enable_vs1(str(wd))

    httpd, port = _start_test_server(str(wd))
    try:
        base = f"http://127.0.0.1:{port}"
        _post_json(base + "/api/game/register", {"player_id": "p1", "player_name": "Alice", "village_name": "Alpha"})
        st, out = _get_json(base + "/api/game/dungeons?player_id=p1")
        assert st == 200
        dgs = out.get("dungeons") or out.get("items") or []
        assert isinstance(dgs, list)
        # If tier3 exists, it must declare required_key (belief: gating is visible).
        tier3 = [d for d in dgs if int(d.get("tier") or 0) == 3]
        if tier3:
            assert isinstance(tier3[0].get("requires_key"), bool) or isinstance(tier3[0].get("required_key_tier"), int)
    finally:
        httpd.shutdown()

def test_belief_expedition_missing_player_is_explicit_error(tmp_path: Path) -> None:
    """Player-belief test: missing player_id yields explicit error, not silent fail."""
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from clients.game_api import service as svc

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)
    _write_json(wd / "world.json", {"schema": "world_v0", "tick": 0})

    httpd, port = svc._start_test_server(workdir=str(wd))
    try:
        st, out = _get_json(f"http://127.0.0.1:{port}/api/game/expeditions/dd_state")
        assert st == 400
        assert out.get("error") == "missing_player_id"
    finally:
        httpd.shutdown()
        httpd.server_close()

def test_belief_dao_list_is_sorted_and_stable(tmp_path: Path) -> None:
    """Player-belief test: proposals list is stable/sorted by created_tick then id."""
    os.environ["AURION_DATA_DIR"] = str(tmp_path)
    from clients.game_api import service as svc

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)
    _write_json(wd / "world.json", {"schema": "world_v0", "tick": 1})

    httpd, port = svc._start_test_server(workdir=str(wd))
    try:
        base = f"http://127.0.0.1:{port}"
        _post_json(base + "/api/game/dao/propose", {"player_id": "p1", "title": "A", "body": "A", "kind": "noop", "payload": {}})
        _post_json(base + "/api/game/dao/propose", {"player_id": "p1", "title": "B", "body": "B", "kind": "noop", "payload": {}})
        st, out = _get_json(base + "/api/game/dao/proposals")
        assert st == 200 and out.get("ok") is True
        props = out.get("proposals") or []
        ids = [str(p.get("proposal_id") or "") for p in props]
        assert ids == sorted(ids)
    finally:
        httpd.shutdown()
        httpd.server_close()
