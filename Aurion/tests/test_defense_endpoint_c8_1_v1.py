"""C8.1 R8 — GET /api/game/defense returns exactly the server truth (retaliation queue + real
economy), computed nowhere but the shared projection. Read-only, player-scoped."""
from __future__ import annotations

import http.client
import json
import tempfile
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import run_tick
from tests._helpers.game_api_server import start_game_api_server


@pytest.fixture
def wd():
    with tempfile.TemporaryDirectory() as td:
        yield Path(td)


def _register(wd: Path):
    (wd / "world.json").write_text(json.dumps(
        {"schema": "world_v0", "seed": "c81_ep", "tick": 0, "season": {"season_id": "S1", "end_tick": 9999}}),
        encoding="utf-8")
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P1", "village_name": "V1", "x": 0, "y": 0}, "reg")
    run_tick(str(wd), "")


def _boot_with_strike(wd: Path):
    _register(wd)
    w = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    w.setdefault("threat", {}).setdefault("by_player", {})["p1"] = 100
    (wd / "world.json").write_text(json.dumps(w), encoding="utf-8")
    run_tick(str(wd), "")


def _get(port: int, path: str, headers: dict | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET", path, headers=headers or {})
    r = conn.getresponse()
    raw = r.read().decode("utf-8")
    conn.close()
    try:
        return r.status, json.loads(raw)
    except json.JSONDecodeError:
        return r.status, {}


# ---- point 5: real session/player mismatch (not just a non-existent id) ----
def test_defense_endpoint_session_player_scoping(wd, monkeypatch):
    from clients.game_api.service import make_session_token
    _register(wd)                                     # p1 registered, no incoming strike
    # turn OFF dev no-auth so the session token path is actually enforced
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "0")
    tok_p1 = make_session_token("p1", current_tick=0, ttl_ticks=1_000_000)
    hdr = {"X-AURION-SESSION": tok_p1}
    world_before = (wd / "world.json").read_bytes()
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        # session A + player A -> 200 (authorized), no incoming -> incoming=false
        st_a, body_a = _get(port, "/api/game/defense?player_id=p1", hdr)
        assert st_a == 200 and body_a["incoming"] is False
        # session A + player B -> 403 (token does not authorize a different player)
        st_b, _b = _get(port, "/api/game/defense?player_id=p2", hdr)
        assert st_b == 403
        # missing player id -> 400
        st_m, _m = _get(port, "/api/game/defense", hdr)
        assert st_m == 400
        # no session at all -> 403 (auth required now)
        st_none, _n = _get(port, "/api/game/defense?player_id=p1")
        assert st_none == 403
    assert (wd / "world.json").read_bytes() == world_before, "GET must not mutate world.json"


def test_defense_endpoint_matches_server_truth(wd):
    _boot_with_strike(wd)
    # direct server truth
    from game.mvp.threat_retaliation_v1 import load_pending, defense_projection
    world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    tick = int(world.get("tick") or 0)
    load_pending(str(wd), world, tick, reconcile=True)
    truth = defense_projection(world, villages, "p1", tick)
    assert truth is not None

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        status, body = _get(port, "/api/game/defense?player_id=p1")
        assert status == 200
        assert body["incoming"] is True and body["player_id"] == "p1"
        # the endpoint is a thin projection: identity, timing and every economy option match the truth
        assert body["retaliation_id"] == truth["retaliation_id"]
        assert body["recommended_action"] == truth["recommended_action"]
        assert body["reason_key"] == truth["reason_key"]
        assert body["arrive_tick"] == truth["arrive_tick"]
        assert body["can_cancel"] == truth["can_cancel"]
        assert body["wall"]["cost"] == truth["wall"]["cost"]
        assert body["wall"]["completes_before_attack"] == truth["wall"]["completes_before_attack"]
        assert body["training"]["cost"] == truth["training"]["cost"]
        assert body["training"]["amount"] == truth["training"]["amount"]
        assert body["patrol"]["food_cost"] == truth["patrol"]["food_cost"]


# ---- point 1: player/session auth contract ----
def test_defense_endpoint_auth_contract(wd):
    _register(wd)  # p1 registered, NO incoming strike
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        # authorized own player, no incoming -> 200 incoming=false
        st_own, own = _get(port, "/api/game/defense?player_id=p1")
        assert st_own == 200 and own["incoming"] is False and own["recommended_action"] == "none"
        # foreign/ghost player id -> 403 (never leaks another player's projection)
        st_ghost, _g = _get(port, "/api/game/defense?player_id=ghost_intruder")
        assert st_ghost == 403
        # missing player id -> 400
        st_bad, _b = _get(port, "/api/game/defense")
        assert st_bad == 400


def test_defense_endpoint_is_read_only(wd):
    _boot_with_strike(wd)
    before = (wd / "world.json").read_bytes()
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        _get(port, "/api/game/defense?player_id=p1")
    assert (wd / "world.json").read_bytes() == before, "GET /api/game/defense must not mutate world.json"
