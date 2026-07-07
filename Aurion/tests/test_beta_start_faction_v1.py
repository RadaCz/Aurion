"""F20 entry flow: beta/start honors a chosen faction (guest fallback intact)."""

from __future__ import annotations

import http.client
import json
from pathlib import Path

import pytest

from game.mvp.tick_runner import init_workdir

from tests._helpers.game_api_server import start_game_api_server

pytestmark = [pytest.mark.api, pytest.mark.product]


def _beta_start(host, port, body):
    conn = http.client.HTTPConnection(host, port, timeout=10)
    try:
        conn.request("POST", "/api/game/beta/start", body=json.dumps(body),
                     headers={"content-type": "application/json"})
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read().decode("utf-8", "replace"))
    finally:
        conn.close()


def _player_faction(workdir: str, player_id: str) -> str:
    players = json.loads(Path(workdir, "players.json").read_text(encoding="utf-8"))
    rec = (players.get("players") or {}).get(player_id) or {}
    return str(rec.get("faction_id") or "")


def test_beta_start_applies_chosen_faction(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=100)

    from clients.game_api import service as game_service

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        # Chosen faction is applied to the registered player.
        st, j = _beta_start("127.0.0.1", port, {"desired_name": "Radek", "faction_id": "sylvan"})
        assert st == 200 and j.get("player_id"), j
        assert _player_faction(str(wd), j["player_id"]) == "sylvan"

        # Unknown faction id falls back to the REGISTER default (never crashes).
        game_service._BETA_START_LAST.clear()  # defeat the 2s idempotence window (no sleeps)
        st, j2 = _beta_start("127.0.0.1", port, {"faction_id": "not_a_faction"})
        assert st == 200 and j2.get("player_id"), j2
        assert j2["player_id"] != j["player_id"]
        assert _player_faction(str(wd), j2["player_id"]) == "ferrogoth"

        # Plain guest flow (skip intro) keeps today's default behavior.
        game_service._BETA_START_LAST.clear()
        st, j3 = _beta_start("127.0.0.1", port, {})
        assert st == 200 and j3.get("player_id"), j3
        assert j3["player_id"] != j2["player_id"]
        assert _player_faction(str(wd), j3["player_id"]) == "ferrogoth"
