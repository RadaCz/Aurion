"""D1.2.1 P0: GET /api/game/dungeon_run must be strictly read-only.

Defect (verified in D1.2): the route called get_dungeon_run(), whose contract
was "get OR CREATE": a GET could create dungeon_runs.json, an ACTIVE run, and
under pve.require_dungeon_key even consume the player's dungeon key.

Contract proven here:
  A. key owned, no run: GET reports available state; key + persistence untouched,
  B. existing ACTIVE run: GET returns it; no files change,
  C. CLEARED run: GET returns cleared state; no recreation, no key consumption,
  D. unknown/foreign player: clean response, no mutation,
  E. 10x GET: byte-identical responses and byte-identical persistence.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.slow_io]

from tests._helpers.http_client import http_json

# Tier-1 dungeon POI for world seed 1 (deterministic map).
POI = (6, 0)
PID = "p1"


def _tree_digest(wd: Path) -> dict:
    """sha256 of every persistence file in the workdir (byte-identity proof)."""
    out = {}
    for p in sorted(wd.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(wd))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def _seed_workdir(wd: Path, *, run: dict | None = None) -> None:
    (wd / "world.json").write_text(json.dumps(
        {"schema": "world_v0", "tick": 10, "seed": 1}, sort_keys=True), encoding="utf-8")
    (wd / "players.json").write_text(json.dumps(
        {"schema": "players_v0", "players": {PID: {"id": PID}}}, sort_keys=True), encoding="utf-8")
    (wd / "villages.json").write_text(json.dumps(
        {"schema": "villages_v0", "villages": {
            "v_001": {"owner_id": PID, "x": 0, "y": 0,
                      "troops": {"militia": 20, "archer": 0},
                      "resources": {"wood": 10, "clay": 10, "iron": 10, "food": 10},
                      "buildings": {"hq": 1}}}}, sort_keys=True), encoding="utf-8")
    (wd / "items.json").write_text(json.dumps(
        {"schema": "items_v1", "players": {PID: {"fungible": {"key/dungeon_t1": 1}}}},
        sort_keys=True), encoding="utf-8")
    (wd / "world_config.json").write_text(json.dumps(
        {"schema": "world_config_v1", "dungeon": {"run_enabled": True},
         "pve": {"require_dungeon_key": True}}, sort_keys=True), encoding="utf-8")
    if run is not None:
        (wd / "dungeon_runs.json").write_text(json.dumps(
            {"schema": "dungeon_runs_v1", "runs": {run["run_id"]: run}}, sort_keys=True),
            encoding="utf-8")


def _run_fixture(status: str) -> dict:
    return {"run_id": f"run_{PID}_{POI[0]}_{POI[1]}", "player_id": PID,
            "poi_id": f"dng_{POI[0]}_{POI[1]}", "x": POI[0], "y": POI[1],
            "tier": 1, "room": 3 if status == "CLEARED" else 2, "modifiers": [],
            "status": status, "key_consumed": True, "started_tick": 5,
            "ended_tick": None, "event_id": None, "winner": None, "outcome": None,
            "cooldown_until_tick": None, "rewards": {}}


def _get(port: int, player_id: str = PID) -> tuple[int, dict]:
    st, data, _ = http_json(
        "127.0.0.1", port, "GET",
        f"/api/game/dungeon_run?player_id={player_id}&x={POI[0]}&y={POI[1]}")
    return st, data


def _keys(wd: Path) -> int:
    fung = ((json.loads((wd / "items.json").read_text(encoding="utf-8"))
             .get("players") or {}).get(PID) or {}).get("fungible") or {}
    return int(fung.get("key/dungeon_t1") or 0)


def test_get_dungeon_run_is_readonly_when_no_run_exists_v1(tmp_path, start_game_api_server) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _seed_workdir(wd)
    before = _tree_digest(wd)
    httpd, port = start_game_api_server(str(wd))
    try:
        st, data = _get(port)
        assert st == 200
        assert data.get("run") in (None, {}), f"GET must not create a run, got {data.get('run')}"
        assert _keys(wd) == 1, "GET consumed a dungeon key"
        assert not (wd / "dungeon_runs.json").exists(), "GET created dungeon_runs.json"
        assert _tree_digest(wd) == before, "GET mutated persistence"
    finally:
        httpd.shutdown()
        if hasattr(httpd, "server_close"):
            httpd.server_close()


def test_get_dungeon_run_returns_existing_active_run_readonly_v1(tmp_path, start_game_api_server) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _seed_workdir(wd, run=_run_fixture("ACTIVE"))
    before = _tree_digest(wd)
    httpd, port = start_game_api_server(str(wd))
    try:
        st, data = _get(port)
        assert st == 200
        run = data.get("run") or {}
        assert str(run.get("status") or "") == "ACTIVE"
        assert int(run.get("room") or 0) == 2
        assert _tree_digest(wd) == before, "GET mutated persistence"
    finally:
        httpd.shutdown()
        if hasattr(httpd, "server_close"):
            httpd.server_close()


def test_get_dungeon_run_cleared_state_no_recreation_v1(tmp_path, start_game_api_server) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _seed_workdir(wd, run=_run_fixture("CLEARED"))
    before = _tree_digest(wd)
    httpd, port = start_game_api_server(str(wd))
    try:
        st, data = _get(port)
        assert st == 200
        run = data.get("run") or {}
        assert str(run.get("status") or "") == "CLEARED"
        assert _keys(wd) == 1, "GET on a cleared run consumed a key"
        assert _tree_digest(wd) == before, "GET mutated persistence"
    finally:
        httpd.shutdown()
        if hasattr(httpd, "server_close"):
            httpd.server_close()


def test_get_dungeon_run_foreign_player_no_mutation_v1(tmp_path, start_game_api_server) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _seed_workdir(wd, run=_run_fixture("ACTIVE"))
    before = _tree_digest(wd)
    httpd, port = start_game_api_server(str(wd))
    try:
        st, data = _get(port, player_id="stranger")
        assert st in (200, 401, 403, 404)
        if st == 200:
            assert data.get("run") in (None, {}), "foreign player must not see another player's run"
        assert _tree_digest(wd) == before, "foreign GET mutated persistence"
    finally:
        httpd.shutdown()
        if hasattr(httpd, "server_close"):
            httpd.server_close()


def test_get_dungeon_run_ten_times_byte_identical_v1(tmp_path, start_game_api_server) -> None:
    wd = tmp_path / "w"
    wd.mkdir()
    _seed_workdir(wd)
    before = _tree_digest(wd)
    httpd, port = start_game_api_server(str(wd))
    try:
        bodies = []
        for _ in range(10):
            st, data = _get(port)
            assert st == 200
            bodies.append(json.dumps(data, sort_keys=True))
        assert len(set(bodies)) == 1, "GET responses must be byte-identical for unchanged state"
        assert _keys(wd) == 1
        assert _tree_digest(wd) == before, "repeated GET mutated persistence"
    finally:
        httpd.shutdown()
        if hasattr(httpd, "server_close"):
            httpd.server_close()
