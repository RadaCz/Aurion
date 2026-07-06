"""D1.2.2: private dungeon GET routes — full session/origin/TG contract per alias."""

from __future__ import annotations

import hashlib
import hmac
import json
import urllib.parse
from pathlib import Path

import pytest

pytestmark = [pytest.mark.slow_io]

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json

POI = (6, 0)
PID = "pA"
DNG_ID = "dng_test_1"

PRIVATE_DUNGEON_GETS = (
    ("/api/game/dungeon_run", f"x={POI[0]}&y={POI[1]}"),
    ("/api/game/dungeons", ""),
    ("/api/game/dungeons/state", f"x={POI[0]}&y={POI[1]}"),
    ("/api/game/dungeons/navigator", ""),
    ("/api/game/dungeons/recent", "limit=5"),
    (f"/api/game/dungeons/{DNG_ID}", ""),
)


def _make_init_data(bot_token: str, user_obj: dict) -> str:
    payload = {
        "auth_date": "1700000000",
        "query_id": "AAEAAAEAAA",
        "user": json.dumps(user_obj, separators=(",", ":"), ensure_ascii=False),
    }
    pairs = [f"{k}={payload[k]}" for k in sorted(payload.keys())]
    data_check_string = "\n".join(pairs).encode("utf-8")
    secret_key = hashlib.sha256(bot_token.encode("utf-8")).digest()
    calc_hash = hmac.new(secret_key, data_check_string, hashlib.sha256).hexdigest()
    payload["hash"] = calc_hash
    return urllib.parse.urlencode(payload)


def _tree_digest(wd: Path) -> dict:
    out = {}
    for p in sorted(wd.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(wd))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def _seed_workdir(wd: Path, *, dungeon_owner: str = "pB") -> None:
    (wd / "world.json").write_text(json.dumps(
        {"schema": "world_v0", "tick": 10, "seed": 1}, sort_keys=True), encoding="utf-8")
    (wd / "players.json").write_text(json.dumps(
        {"schema": "players_v0", "players": {PID: {"id": PID}, "pB": {"id": "pB"}}},
        sort_keys=True), encoding="utf-8")
    (wd / "items.json").write_text(json.dumps(
        {"schema": "items_v1", "schema_version": 1, "players": {
            PID: {"fungible": {"key/dungeon_t1": 1}},
            "pB": {"fungible": {"key/dungeon_t1": 3}}}}, sort_keys=True), encoding="utf-8")
    (wd / "dungeon_runs.json").write_text(json.dumps(
        {"schema": "dungeon_runs_v1", "runs": {
            f"run_pB_{POI[0]}_{POI[1]}": {
                "run_id": f"run_pB_{POI[0]}_{POI[1]}", "player_id": "pB",
                "poi_id": f"dng_{POI[0]}_{POI[1]}", "x": POI[0], "y": POI[1],
                "tier": 1, "room": 2, "modifiers": [], "status": "ACTIVE",
                "key_consumed": True, "started_tick": 5, "ended_tick": None,
                "event_id": None, "winner": None, "outcome": None,
                "cooldown_until_tick": None, "rewards": {}}}}, sort_keys=True),
        encoding="utf-8")
    (wd / "world_config.json").write_text(json.dumps(
        {"schema": "world_config_v1", "dungeon": {"run_enabled": True},
         "pve": {"require_dungeon_key": True}}, sort_keys=True), encoding="utf-8")
    (wd / "dungeons.json").write_text(json.dumps(
        {"schema": "dungeons_v1", "items": [{
            "dungeon_id": DNG_ID, "owner_id": dungeon_owner, "status": "ACTIVE",
            "template_key": "tutorial", "step_idx": 0}]}, sort_keys=True), encoding="utf-8")


def _get_route(port: int, path: str, query: str, player_id: str | None,
               headers: dict | None = None) -> tuple[int, dict]:
    qparts = []
    if player_id is not None:
        qparts.append(f"player_id={player_id}")
    if query:
        qparts.append(query)
    qs = "&".join(qparts)
    url = f"{path}?{qs}" if qs else path
    st, data, _ = http_json("127.0.0.1", port, "GET", url, headers=headers or {})
    return st, data


def _session(port: int) -> tuple[str, str]:
    st, start, _ = http_json("127.0.0.1", port, "POST", "/api/game/session/start",
                             body={"client": "web"})
    assert st == 200
    return str(start.get("session_token") or ""), str(start.get("player_id") or "")


@pytest.mark.parametrize("path,extra_q", PRIVATE_DUNGEON_GETS)
def test_private_dungeon_get_missing_player_id_open_beta_v1(
    tmp_path, monkeypatch, path: str, extra_q: str,
) -> None:
    monkeypatch.setenv("AURION_MODE", "open_beta")
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    wd = tmp_path / "w"
    wd.mkdir()
    _seed_workdir(wd)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        before = _tree_digest(wd)
        st, data, _ = http_json("127.0.0.1", port, "GET", f"{path}?{extra_q}" if extra_q else path)
        assert st == 400
        assert data.get("error") == "missing_player_id"
        assert _tree_digest(wd) == before


@pytest.mark.parametrize("path,extra_q", PRIVATE_DUNGEON_GETS)
def test_private_dungeon_get_no_session_open_beta_v1(
    tmp_path, monkeypatch, path: str, extra_q: str,
) -> None:
    monkeypatch.setenv("AURION_MODE", "open_beta")
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    wd = tmp_path / "w"
    wd.mkdir()
    _seed_workdir(wd)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        before = _tree_digest(wd)
        st, data = _get_route(port, path, extra_q, PID)
        assert st == 403, f"{path}: {data}"
        assert data.get("error") == "unauthorized"
        assert _tree_digest(wd) == before


@pytest.mark.parametrize("path,extra_q", PRIVATE_DUNGEON_GETS)
def test_private_dungeon_get_session_owner_open_beta_v1(
    tmp_path, monkeypatch, path: str, extra_q: str,
) -> None:
    monkeypatch.setenv("AURION_MODE", "open_beta")
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    wd = tmp_path / "w"
    wd.mkdir()
    _seed_workdir(wd)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        tok, sess_pid = _session(port)
        after_session = _tree_digest(wd)
        st, data = _get_route(port, path, extra_q, sess_pid, headers={"X-AURION-SESSION": tok})
        if path.endswith(f"/{DNG_ID}"):
            assert st == 403 and data.get("error") == "forbidden"
        else:
            assert st == 200, f"{path}: {data}"
        assert _tree_digest(wd) == after_session


@pytest.mark.parametrize("path,extra_q", PRIVATE_DUNGEON_GETS)
def test_private_dungeon_get_cross_player_open_beta_v1(
    tmp_path, monkeypatch, path: str, extra_q: str,
) -> None:
    monkeypatch.setenv("AURION_MODE", "open_beta")
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    wd = tmp_path / "w"
    wd.mkdir()
    _seed_workdir(wd)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        tok, _ = _session(port)
        after_session = _tree_digest(wd)
        st, data = _get_route(port, path, extra_q, "pB", headers={"X-AURION-SESSION": tok})
        assert st == 403, f"{path}: {data}"
        assert data.get("error") == "unauthorized"
        body = json.dumps(data)
        assert "player_owns_key" not in body and '"room": 2' not in body
        assert _tree_digest(wd) == after_session


@pytest.mark.parametrize("path,extra_q", PRIVATE_DUNGEON_GETS)
def test_private_dungeon_get_localhost_frictionless_v1(
    tmp_path, path: str, extra_q: str,
) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _seed_workdir(wd)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        before = _tree_digest(wd)
        st, data = _get_route(port, path, extra_q, PID)
        if path.endswith(f"/{DNG_ID}"):
            assert st == 403 and data.get("error") == "forbidden"
        else:
            assert st == 200, f"{path}: {data}"
        assert _tree_digest(wd) == before


@pytest.mark.parametrize("path,extra_q", PRIVATE_DUNGEON_GETS)
def test_private_dungeon_get_bad_origin_open_beta_v1(
    tmp_path, monkeypatch, path: str, extra_q: str,
) -> None:
    monkeypatch.setenv("AURION_MODE", "open_beta")
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    wd = tmp_path / "w"
    wd.mkdir()
    _seed_workdir(wd)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        before = _tree_digest(wd)
        st, data = _get_route(
            port, path, extra_q, PID,
            headers={"Origin": "http://evil.example.com"})
        assert st == 403
        assert data.get("error") == "bad_origin"
        assert _tree_digest(wd) == before


@pytest.mark.parametrize("path,extra_q", PRIVATE_DUNGEON_GETS)
def test_private_dungeon_get_telegram_verified_open_beta_v1(
    tmp_path, monkeypatch, path: str, extra_q: str,
) -> None:
    monkeypatch.setenv("AURION_MODE", "open_beta")
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "1")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "TEST_TOKEN")
    wd = tmp_path / "w"
    wd.mkdir()
    _seed_workdir(wd, dungeon_owner="tg_123")
    init_data = _make_init_data("TEST_TOKEN", {"id": 123, "first_name": "T"})
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        before = _tree_digest(wd)
        st, data = _get_route(
            port, path, extra_q, "tg_123",
            headers={"X-TG-InitData": init_data})
        if path.endswith(f"/{DNG_ID}"):
            assert st == 200, f"{path}: {data}"
        else:
            assert st == 200, f"{path}: {data}"
        assert _tree_digest(wd) == before


def test_dungeon_run_get_never_exposes_other_players_state_v1(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_MODE", "open_beta")
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    wd = tmp_path / "w"
    wd.mkdir()
    _seed_workdir(wd)
    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        tok, sess_pid = _session(port)
        st, data = _get_route(
            port, "/api/game/dungeon_run", f"x={POI[0]}&y={POI[1]}",
            sess_pid, headers={"X-AURION-SESSION": tok})
        assert st == 200
        assert data.get("run") in (None, {})
        assert data.get("player_owns_key") is False
        assert "pB" not in json.dumps(data)
