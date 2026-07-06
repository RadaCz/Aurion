import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.metrics import week_id_from_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _write_json(p: Path, obj: object) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_weekly_rewards_v1_disabled_by_default(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/beta/start",
            body={"client": "web", "version": "v176", "desired_name": None},
        )
        assert st == 200
        assert obj.get("ok") is True
        pid = obj.get("player_id")
        assert isinstance(pid, str) and pid.startswith("guest_")

        st2, w, _hdrs = http_json("127.0.0.1", port, "GET", f"/api/game/weekly?player_id={pid}")
        assert st2 == 200
        assert w.get("enabled") is False


def test_weekly_rewards_v1_claim_happy_path_and_idempotence(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=30)

    # Enable weekly rewards v1 and reduce the target for a fast deterministic test.
    cfg_path = wd / "world_config.json"
    _write_json(
        cfg_path,
        {
            "schema": "world_config_v1",
            "profile": "custom",
            "weekly_rewards": {
                "v1_enabled": True,
                "points_target": 1,
                "points_weights": {"raid_wins": 1, "dungeon_clears": 3, "trades": 1, "votes": 2},
                "reward": {"wood": 10, "clay": 0, "iron": 0, "food": 0},
                "score_bonus": 5,
            },
        },
    )

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/beta/start",
            body={"client": "web", "version": "v176", "desired_name": None},
        )
        assert st == 200
        assert obj.get("ok") is True
        pid = obj.get("player_id")
        assert isinstance(pid, str) and pid.startswith("guest_")

        # Apply one tick so REGISTER is processed.
        contract = str(Path("game") / "contracts" / "game_contract_v0.json")
        run_tick(str(wd), contract)

        # Seed weekly stats for current week so the player can claim.
        world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
        tick = int(world.get("tick") or 0)
        week_id = int(week_id_from_tick(str(wd), tick=tick))
        stats_path = wd / "weekly_stats.json"
        _write_json(
            stats_path,
            {
                "schema": "weekly_stats_v1",
                "weeks": {str(week_id): {pid: {"raid_wins": 1, "dungeon_clears": 0, "trades": 0, "votes": 0}}},
            },
        )

        st2, status, _hdrs = http_json("127.0.0.1", port, "GET", f"/api/game/weekly?player_id={pid}")
        assert st2 == 200
        assert status.get("enabled") is True
        assert int(status.get("progress") or 0) >= 1
        assert status.get("claimed") is False

        # Claim should be queued and recorded idempotently.
        st3, claim1, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/weekly/claim",
            body={"player_id": pid, "client_request_id": "test_weekly_claim_1"},
        )
        assert st3 == 200
        assert claim1.get("ok") is True
        assert claim1.get("queued") is True

        # Second claim must be idempotent.
        st4, claim2, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/weekly/claim",
            body={"player_id": pid, "client_request_id": "test_weekly_claim_2"},
        )
        assert st4 == 200
        assert claim2.get("ok") is True
        assert claim2.get("idempotent") is True
