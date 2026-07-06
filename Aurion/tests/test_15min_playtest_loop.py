"""KROK 99: 15-minute playtest loop gate test (API-level).

What this test proves:
- A fresh player can be created via /api/game/beta/start.
- Onboarding AUTO can drive a playable loop by writing commands.
- The tick runner can process those commands deterministically.
- The loop produces at least one battle report with a replay reference.

What this test does NOT prove:
- UI rendering correctness in a real browser.
"""

from __future__ import annotations

from pathlib import Path
import json

import pytest

from game.mvp.tick_runner import init_workdir, run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


pytestmark = [pytest.mark.t1]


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


def _drive_onboarding_until_attack(*, port: int, wd: Path, contract: str, player_id: str) -> list[str]:
    """Advance onboarding deterministically until it enqueues an ATTACK.

    Returns a list of command types observed in applied[] across steps.
    """
    observed: list[str] = []
    saw_attack = False

    for _i in range(40):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/onboarding/advance",
            body={"player_id": player_id, "mode": "AUTO", "max_steps": 6},
        )
        assert st == 200
        assert obj.get("ok") is True

        applied = obj.get("applied") if isinstance(obj.get("applied"), list) else []
        for a in applied:
            if isinstance(a, dict):
                c = str(a.get("cmd") or "").strip()
                if c:
                    observed.append(c)
                    if c == "ATTACK":
                        saw_attack = True

        run_tick(str(wd), contract)

        if saw_attack:
            break

    assert saw_attack is True
    return observed


def test_15min_playtest_loop(tmp_path: Path, monkeypatch) -> None:
    """KROK 99: API-level 15-minute playtest loop.

    Gate: requires evidence of combat (battle report + replay) created via the same
    endpoints the UI uses (beta/start + onboarding/advance).
    """
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=900)

    contract = str(Path("game") / "contracts" / "game_contract_v0.json")

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, obj, _hdrs = http_json(
            "127.0.0.1",
            port,
            "POST",
            "/api/game/beta/start",
            body={"client": "web", "version": "krok99", "desired_name": None},
        )
        assert st == 200
        assert obj.get("ok") is True

        pid = str(obj.get("player_id") or "").strip()
        assert pid.startswith("guest_")

        # Process REGISTER.
        run_tick(str(wd), contract)

        observed_cmds = _drive_onboarding_until_attack(port=port, wd=wd, contract=contract, player_id=pid)

        # Simulate a short slice of "15 minutes" worth of ticks to allow travel/jobs to resolve.
        for _i in range(120):
            run_tick(str(wd), contract)

        rep, replay = _find_battle_report_with_replay(wd)
        assert rep.startswith("battle_")
        assert isinstance(replay, str) and replay

        # Minimal sanity: onboarding produced at least one non-trivial command besides REGISTER.
        assert any(
            c in observed_cmds
            for c in ["ATTACK", "SCOUT_SEND", "EXPEDITION_SEND", "EXPEDITION", "VILLAGE_BUILD_START"]
        )
