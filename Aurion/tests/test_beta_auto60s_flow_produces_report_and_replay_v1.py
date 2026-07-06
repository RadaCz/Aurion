from pathlib import Path

import json

from game.mvp.tick_runner import init_workdir, run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _find_battle_report_with_replay(wd: Path) -> tuple[str, str]:
    reports = wd / "reports"
    assert reports.exists() and reports.is_dir()
    files = sorted(reports.glob("battle_*.json"))
    for p in files:
        r = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(r, dict):
            continue
        rr = r.get("replay_ref") if isinstance(r.get("replay_ref"), dict) else {}
        rpath = str((rr or {}).get("path") or "").strip()
        if rpath.startswith("replays/"):
            return str(p.name), rpath.split("/", 1)[1]
    raise AssertionError("missing battle report with replay_ref")


def test_beta_auto60s_flow_produces_report_and_replay(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=60)

    contract = str(Path("game") / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={"client": "web", "version": "auto60", "desired_name": None})
        assert st == 200
        assert obj.get("ok") is True
        pid = str(obj.get("player_id") or "")
        assert pid.startswith("guest_")

        # Process REGISTER.
        run_tick(str(wd), contract)

        # Advance deterministically until ATTACK is actually enqueued (troops must exist).
        saw_attack = False
        for _i in range(15):
            st2, obj2, _hdrs = http_json("127.0.0.1", port, "POST", "/api/game/onboarding/advance", body={"player_id": pid, "mode": "AUTO", "max_steps": 6})
            assert st2 == 200
            assert obj2.get("ok") is True
            applied = obj2.get("applied") if isinstance(obj2.get("applied"), list) else []
            if any(isinstance(a, dict) and a.get("cmd") == "ATTACK" for a in applied):
                saw_attack = True
                break
            run_tick(str(wd), contract)
        assert saw_attack is True

        # Simulate ~60s beta ticker: 30 ticks @ 2s.
        for _i in range(30):
            run_tick(str(wd), contract)

        rep, replay = _find_battle_report_with_replay(wd)
        assert rep.startswith("battle_")
        assert isinstance(replay, str) and replay
