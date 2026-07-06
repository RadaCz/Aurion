"""HTTP E2E smoke: play the core game loop through the real HTTP surface.

Why this lane exists
--------------------
The full unit suite (1250+ tests) was green while the game was unplayable:
- beta/start re-initialised the world on every call (wrong world.json path check)
- quick/build submitted the legacy-disabled BUILD command (built nothing, silently)
- dungeon runs were disabled by world_config default (run_enabled=False)
- the local stack had no ticker, so nothing ever progressed

None of those are visible to unit tests of individual modules. One scripted
play-through over HTTP catches the whole class. This test is the "does the
game actually run" gate: guest boot -> build -> tick -> dungeon raid ->
leaderboard, plus a regression check that a second guest does NOT reset the
world.

Determinism notes
-----------------
- workdir is pre-initialised with seed=1, so map POIs are stable
  (the tile generator is seed-driven; a dungeon POI exists within r=4).
- ticks are driven explicitly via run_tick (no env/auto-tick dependence).
- all client_request_ids are explicit constants (idempotent on rerun).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.quests_v1 import building_level
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.http_client import http_json

pytestmark = [pytest.mark.t1, pytest.mark.smoke, pytest.mark.slow_io]


def _reset_beta_start_cache() -> None:
    """beta/start is idempotent per (ip, workdir) for a 2s wall-clock window
    (double-click protection). Tests boot multiple guests back-to-back, so we
    clear the cache deterministically instead of sleeping."""
    from clients.game_api import service as game_service
    game_service._BETA_START_LAST.clear()


def _contract(wd: Path) -> str:
    # init_workdir writes a contract into the workdir (same convention as
    # test_telegram_player_belief_v2_command_and_tick).
    return str(wd / "contract.json")


def _tick(wd: Path, n: int = 1) -> None:
    for _ in range(int(n)):
        run_tick(str(wd), _contract(wd))


def _prep_workdir(tmp_path: Path) -> Path:
    wd = tmp_path / "game_workdir"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=500)
    # Dungeon runs are disabled by world_config DEFAULTS; the smoke needs them.
    # load_world_config deep-merges this file over DEFAULTS.
    (wd / "world_config.json").write_text(
        json.dumps({"schema": "world_config_v1", "dungeon": {"run_enabled": True},
                    "pve": {"require_dungeon_key": False}}),
        encoding="utf-8",
    )
    return wd


def test_game_http_e2e_core_loop(tmp_path, http_host, start_game_api_server):
    wd = _prep_workdir(tmp_path)
    httpd, port = start_game_api_server(str(wd))
    try:
        # ---- 1. Guest boot -------------------------------------------------
        st, boot, _h = http_json(
            http_host, port, "POST", "/api/game/beta/start",
            body={"client": "e2e_smoke", "version": "v2", "scan_radius": 3},
        )
        assert st == 200, boot
        assert boot.get("ok") is True
        player_id = str(boot.get("player_id") or "")
        village_id = str(boot.get("village_id") or "")
        token = str(boot.get("session_token") or "")
        assert player_id and token

        # beta/start applies REGISTER via an internal tick; tolerate one
        # extra explicit tick if the apply was deferred.
        st, me, _h = http_json(http_host, port, "GET", f"/api/game/me?player_id={player_id}")
        assert st == 200, me
        if not me.get("has_village"):
            _tick(wd)
            st, me, _h = http_json(http_host, port, "GET", f"/api/game/me?player_id={player_id}")
        assert me.get("has_village") is True, me
        village_id = str(me.get("village_id") or village_id)
        assert village_id, me

        # ---- 2. Status shows live resources --------------------------------
        st, status0, _h = http_json(http_host, port, "GET", f"/api/game/status?player_id={player_id}")
        assert st == 200
        res0 = ((status0.get("village") or {}).get("resources") or {})
        assert int(res0.get("wood") or 0) > 0, "starter pack must grant resources"

        # ---- 3. Build a farm through the quick endpoint ---------------------
        # Regression: quick/build must submit VILLAGE_BUILD_START (canonical),
        # not the legacy-disabled BUILD that silently built nothing.
        st, built, _h = http_json(
            http_host, port, "POST",
            f"/api/game/quick/build?building=farm&player_id={player_id}",
            body={"player_id": player_id, "session_token": token,
                  "client_request_id": "e2e_build_farm_1"},
        )
        assert st == 200, built
        assert built.get("status") == "ok", built

        # farm build at level 1 takes 4 ticks; give it 6.
        _tick(wd, 6)

        st, village, _h = http_json(
            http_host, port, "GET",
            f"/api/game/village?vid={village_id}&player_id={player_id}",
        )
        assert st == 200, village
        assert building_level(village.get("buildings") or {}, "farm") >= 1, \
            f"farm/crop_field must be built after 6 ticks: {village.get('buildings')}"
        res1 = village.get("resources") or {}
        assert int(res1.get("food") or 0) != int(res0.get("food") or 0) or \
               int(res1.get("wood") or 0) != int(res0.get("wood") or 0), \
            "resources must change across ticks (ticker/production alive)"

        # ---- 4. Map exposes tiles and a dungeon POI -------------------------
        st, gmap, _h = http_json(
            http_host, port, "GET",
            f"/api/game/map?cx=0&cy=0&r=4&player_id={player_id}",
        )
        assert st == 200
        tiles = gmap.get("tiles") or []
        assert len(tiles) == 81, f"r=4 window must be 9x9, got {len(tiles)}"
        dungeons = [t for t in tiles
                    if isinstance(t, dict) and (t.get("poi") or {}).get("type") == "dungeon"]
        assert dungeons, "seed=1 world must expose a dungeon POI within r=4"
        dx, dy = int(dungeons[0]["x"]), int(dungeons[0]["y"])

        # ---- 5. Market endpoint answers (offers may be empty in fresh world)
        st, market, _h = http_json(
            http_host, port, "GET", f"/api/game/market/list_offers?player_id={player_id}",
        )
        assert st == 200, market
        assert "offers" in market, market

        # ---- 6. Hero create -> visible via API ------------------------------
        st, hc, _h = http_json(
            http_host, port, "POST", "/api/game/command",
            body={"player_id": player_id, "session_token": token,
                  "type": "HERO_CREATE",
                  "payload": {"hero_id": f"hero_{player_id}", "name": "Hero"},
                  "client_request_id": "e2e_hero_1"},
        )
        assert st == 200, hc
        _tick(wd)
        st, hero, _h = http_json(http_host, port, "GET", f"/api/game/hero?player_id={player_id}")
        assert st == 200
        assert hero.get("exists") is True, hero

        # ---- 7. Dungeon run lifecycle ---------------------------------------
        st, drun, _h = http_json(
            http_host, port, "GET",
            f"/api/game/dungeon_run?player_id={player_id}&x={dx}&y={dy}",
        )
        assert st == 200, drun
        assert drun.get("run") is None, "GET must remain a read-only lookup"

        st, raid, _h = http_json(
            http_host, port, "POST", "/api/game/command",
            body={"player_id": player_id, "session_token": token,
                  "type": "DUNGEON_RAID",
                  "payload": {"x": dx, "y": dy, "choice": "hold",
                              "troops": {"militia": 1}},
                  "client_request_id": "e2e_raid_1"},
        )
        assert st == 200, raid
        assert raid.get("status") == "ok", raid
        _tick(wd)

        st, drun2, _h = http_json(
            http_host, port, "GET",
            f"/api/game/dungeon_run?player_id={player_id}&x={dx}&y={dy}",
        )
        assert st == 200
        run2 = drun2.get("run") or {}
        # The raid must have resolved a room battle: either an outcome was
        # recorded or the room advanced past 1. "Rejected silently" fails here.
        assert run2.get("outcome") in ("win", "loss") or int(run2.get("room") or 1) > 1, run2

        st, status2, _h = http_json(http_host, port, "GET", f"/api/game/status?player_id={player_id}")
        assert st == 200
        ev_types = [e.get("type") for e in (status2.get("events_recent") or []) if isinstance(e, dict)]
        assert "DUNGEON_ROOM_COMPLETED" in ev_types or "DUNGEON_CLEARED" in ev_types, ev_types
        assert "DUNGEON_REJECTED" not in ev_types, \
            f"raid must not be rejected (run_enabled? travel gate?): {status2.get('events_recent')}"

        # ---- 8. Leaderboard sees the player ---------------------------------
        st, lb, _h = http_json(http_host, port, "GET", "/api/game/leaderboard?limit=10")
        assert st == 200
        lb_ids = [str(it.get("player_id")) for it in (lb.get("items") or []) if isinstance(it, dict)]
        assert player_id in lb_ids, f"player with built farm must rank: {lb_ids}"

        # ---- 9. REGRESSION: second guest must NOT reset the world -----------
        world_before = json.loads((wd / "world.json").read_text(encoding="utf-8"))
        tick_before = int(world_before.get("tick") or 0)
        assert tick_before > 0

        _reset_beta_start_cache()
        st, boot2, _h = http_json(
            http_host, port, "POST", "/api/game/beta/start",
            body={"client": "e2e_smoke_second", "version": "v2", "scan_radius": 3},
        )
        assert st == 200, boot2
        assert str(boot2.get("player_id") or "") != player_id

        world_after = json.loads((wd / "world.json").read_text(encoding="utf-8"))
        assert int(world_after.get("tick") or 0) >= tick_before, \
            "beta/start must never reset the world (regression: world.json path check)"

        st, me_again, _h = http_json(http_host, port, "GET", f"/api/game/me?player_id={player_id}")
        assert st == 200
        assert me_again.get("has_village") is True, \
            "first player's village must survive a second guest boot"
        assert str(me_again.get("village_id") or "") == village_id
    finally:
        httpd.shutdown()


def test_game_http_travel_flow(tmp_path, http_host, start_game_api_server):
    """Travel loop: profile exposes roaming position, TRAVEL_START moves it,
    and arriving at a dungeon POI satisfies DUNGEON_ENTER's travel gate."""
    wd = _prep_workdir(tmp_path)
    httpd, port = start_game_api_server(str(wd))
    try:
        st, boot, _h = http_json(
            http_host, port, "POST", "/api/game/beta/start",
            body={"client": "e2e_travel", "version": "v2", "scan_radius": 3},
        )
        assert st == 200, boot
        player_id = str(boot.get("player_id") or "")
        if not (boot.get("village_id") or ""):
            _tick(wd)

        # Profile exposes roaming position (px/py) + travel struct.
        st, prof, _h = http_json(http_host, port, "GET", f"/api/game/profile?player_id={player_id}")
        assert st == 200, prof
        assert prof.get("registered") is True, prof
        assert prof.get("px") is not None and prof.get("py") is not None, \
            f"profile must expose roaming position: {prof}"
        start_xy = (int(prof["px"]), int(prof["py"]))

        # Find a dungeon POI to travel to.
        st, gmap, _h = http_json(
            http_host, port, "GET", f"/api/game/map?cx=0&cy=0&r=4&player_id={player_id}",
        )
        dungeons = [t for t in (gmap.get("tiles") or [])
                    if isinstance(t, dict) and (t.get("poi") or {}).get("type") == "dungeon"]
        assert dungeons
        dx, dy = int(dungeons[0]["x"]), int(dungeons[0]["y"])
        assert (dx, dy) != start_xy

        st, tr, _h = http_json(
            http_host, port, "POST", "/api/game/command",
            body={"player_id": player_id, "type": "TRAVEL_START",
                  "payload": {"to_x": dx, "to_y": dy},
                  "client_request_id": "e2e_travel_1"},
        )
        assert st == 200, tr
        assert tr.get("status") == "ok", tr

        # travel_time_ticks defaults to a few ticks per tile; walk generously.
        dist = abs(dx - start_xy[0]) + abs(dy - start_xy[1])
        _tick(wd, dist * 5 + 2)

        st, prof2, _h = http_json(http_host, port, "GET", f"/api/game/profile?player_id={player_id}")
        assert st == 200
        assert (int(prof2.get("px")), int(prof2.get("py"))) == (dx, dy), \
            f"player must arrive at {dx},{dy}: {prof2}"
        assert not ((prof2.get("travel") or {}).get("active")), prof2

        # Canonical dungeon flow: at-location DUNGEON_ENTER passes the travel
        # gate (the MVP fill derives hero/village/squad from SSOT state).
        st, de, _h = http_json(
            http_host, port, "POST", "/api/game/command",
            body={"player_id": player_id, "type": "DUNGEON_ENTER",
                  "payload": {"x": dx, "y": dy, "tier": 1},
                  "client_request_id": "e2e_denter_1"},
        )
        assert st == 200, de
        assert de.get("status") == "ok", de
        _tick(wd)

        st, status, _h = http_json(http_host, port, "GET", f"/api/game/status?player_id={player_id}")
        events = [e for e in (status.get("events_recent") or []) if isinstance(e, dict)]
        rejected = [e for e in events
                    if e.get("type") in ("DUNGEON_REJECTED", "COMMAND_REJECTED")
                    and "travel_required" in str((e.get("payload") or {}).get("code") or "")]
        assert not rejected, f"travel gate must pass after arriving: {rejected}"
    finally:
        httpd.shutdown()


def test_game_http_dao_flow(tmp_path, http_host, start_game_api_server):
    """DAO loop: propose -> listed -> another player votes -> vote recorded."""
    wd = _prep_workdir(tmp_path)
    httpd, port = start_game_api_server(str(wd))
    try:
        st, boot_a, _h = http_json(http_host, port, "POST", "/api/game/beta/start",
                                   body={"client": "e2e_dao_a", "version": "v2", "scan_radius": 3})
        assert st == 200, boot_a
        pid_a = str(boot_a.get("player_id") or "")
        _reset_beta_start_cache()
        st, boot_b, _h = http_json(http_host, port, "POST", "/api/game/beta/start",
                                   body={"client": "e2e_dao_b", "version": "v2", "scan_radius": 3})
        assert st == 200, boot_b
        pid_b = str(boot_b.get("player_id") or "")
        assert pid_a and pid_b and pid_a != pid_b

        from tests._helpers.vs1 import ensure_vs1_contract_surfaces

        ensure_vs1_contract_surfaces(str(wd), "dao")

        st, prop, _h = http_json(
            http_host, port, "POST", "/api/dao/propose",
            body={"created_by": pid_a, "type": "END_SEASON", "payload": {},
                  "client_request_id": "e2e_dao_propose_1"},
        )
        assert st == 200, prop
        assert prop.get("status") == "ok", prop
        _tick(wd)

        st, plist, _h = http_json(http_host, port, "GET", "/api/dao/proposals")
        assert st == 200, plist
        actives = plist.get("active_proposals") or []
        ours = [p for p in actives if p.get("type") == "END_SEASON"]
        assert ours, f"proposal must be listed after tick: {actives}"
        proposal_id = str(ours[0].get("proposal_id") or "")
        assert proposal_id

        st, vote, _h = http_json(
            http_host, port, "POST", "/api/dao/vote",
            body={"proposal_id": proposal_id, "vote": "yes", "voter": pid_b,
                  "client_request_id": "e2e_dao_vote_1"},
        )
        assert st == 200, vote
        assert vote.get("status") == "ok", vote
        _tick(wd)

        st, plist2, _h = http_json(http_host, port, "GET", "/api/dao/proposals")
        assert st == 200
        ours2 = [p for p in (plist2.get("active_proposals") or [])
                 if p.get("proposal_id") == proposal_id]
        # Either still active with the vote recorded, or already accepted/enacted.
        if ours2:
            yes_votes = ((ours2[0].get("votes") or {}).get("yes") or [])
            assert pid_b in yes_votes, f"vote must be recorded: {ours2[0]}"
    finally:
        httpd.shutdown()


def test_game_http_dev_tick_endpoint(monkeypatch, tmp_path, http_host, start_game_api_server):
    """DEV tick endpoint advances the world N ticks (and is dev-gated)."""
    wd = _prep_workdir(tmp_path)
    httpd, port = start_game_api_server(str(wd))
    try:
        monkeypatch.setenv("AURION_DEV_MODE", "0")
        st, denied, _h = http_json(http_host, port, "POST", "/api/game/dev/tick?n=1", body={})
        assert st == 403, denied

        monkeypatch.setenv("AURION_DEV_MODE", "1")
        world0 = json.loads((wd / "world.json").read_text(encoding="utf-8"))
        t0 = int(world0.get("tick") or 0)
        st, adv, _h = http_json(http_host, port, "POST", "/api/game/dev/tick?n=3", body={})
        assert st == 200, adv
        assert adv.get("ok") is True
        assert int(adv.get("ticks_advanced") or 0) == 3
        assert int(adv.get("tick") or 0) == t0 + 3
    finally:
        httpd.shutdown()
