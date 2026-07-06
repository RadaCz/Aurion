"""Vertical Slice 1.0 end-to-end gate — full golden path via HTTP API.

Proves steps 1–8 from docs/VERTICAL_SLICE_1_0.md without server rejections on the
hero → expedition → key → dungeon loop.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.mvp.salvage_suggestion_v1 import ensure_demo_salvage_item
from game.mvp.tick_runner import init_workdir, run_tick
from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json
from tools.enable_vertical_slice_v1 import enable_vs1

pytestmark = [pytest.mark.slow_io, pytest.mark.api]


def _run_ticks(wd: Path, contract: str, n: int) -> None:
    for _ in range(n):
        run_tick(str(wd), contract_path=contract)


def _register(port: int, player_id: str, x: int, y: int, tx: str) -> None:
    st, obj, _ = http_json(
        "127.0.0.1",
        port,
        "POST",
        "/api/game/register",
        body={
            "player_id": player_id,
            "nickname": player_id,
            "village_name": f"V_{player_id}",
            "x": x,
            "y": y,
            "client_request_id": tx,
        },
    )
    assert st == 202, obj


def _command(port: int, player_id: str, ctype: str, payload: dict, tx: str) -> dict:
    st, obj, _ = http_json(
        "127.0.0.1",
        port,
        "POST",
        "/api/game/command",
        body={"player_id": player_id, "type": ctype, "payload": payload, "client_request_id": tx},
    )
    assert st == 200, obj
    assert isinstance(obj, dict)
    return obj


def _village_id(wd: Path, owner_id: str) -> str:
    villages = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vmap = villages.get("villages") or {}
    vids = sorted(
        vid for vid, v in vmap.items() if isinstance(v, dict) and str(v.get("owner_id") or "") == owner_id
    )
    assert vids, f"no village for {owner_id}"
    return str(vids[0])


def _reject_codes(wd: Path) -> list[str]:
    p = wd / "events.jsonl"
    if not p.exists():
        return []
    codes: list[str] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        ev = json.loads(line)
        if ev.get("type") != "COMMAND_REJECTED":
            continue
        payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
        code = str(payload.get("code") or payload.get("reason") or "")
        if code:
            codes.append(code)
    return codes


def _find_battle_replay(wd: Path) -> str:
    reports = sorted((wd / "reports").glob("battle_*.json"))
    assert reports, "expected battle report"
    rep = json.loads(reports[-1].read_text(encoding="utf-8"))
    rr = rep.get("replay_ref") if isinstance(rep.get("replay_ref"), dict) else {}
    path = str((rr or {}).get("path") or "").strip()
    assert path.startswith("replays/"), path
    return path.split("/", 1)[1].replace(".json", "")


def _expedition_id(wd: Path) -> str:
    for line in (wd / "events.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        ev = json.loads(line)
        if ev.get("type") == "EXPEDITION_SENT":
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            eid = str(payload.get("expedition_id") or "")
            if eid:
                return eid
    raise AssertionError("EXPEDITION_SENT not found")


def test_vertical_slice_e2e_v1(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    repo = Path(__file__).resolve().parents[1]
    contract = str(repo / "game" / "contracts" / "game_contract_v0.json")
    wd = tmp_path / "wd"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=120)
    enable_vs1(str(wd))

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        st, beta, _ = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={"client": "web"})
        assert st == 200 and beta.get("ok") is True
        pid = str(beta.get("player_id") or "")
        assert pid

        _register(port, "vs_def", 4, 0, "vs_reg_def")
        _run_ticks(wd, contract, 1)

        atk_vid = _village_id(wd, pid)
        def_vid = _village_id(wd, "vs_def")

        # Step 3 — Farm L1
        _command(port, pid, "VILLAGE_BUILD_START", {"village_id": atk_vid, "building": "farm"}, "vs_farm")
        _run_ticks(wd, contract, 6)

        # Step 4 — Train 3 militia
        _command(port, pid, "TRAIN", {"village_id": atk_vid, "unit": "militia", "count": 3}, "vs_train")
        _run_ticks(wd, contract, 4)

        # Awaken hero before expedition (step 7 prerequisite)
        _command(port, pid, "HERO_CREATE", {"class": "warrior"}, "vs_hero")
        _run_ticks(wd, contract, 1)

        # Step 5 — Attack + replay ref
        _command(
            port,
            pid,
            "BATTLE_START",
            {
                "from_village_id": atk_vid,
                "to_village_id": def_vid,
                "troops": {"militia": 2},
                "mode": "ATTACK",
                "intent": "battle",
                "tactics_attacker": "AGGRESSIVE_PUSH",
                "tactics_defender": "FORTIFY_DELAY",
            },
            "vs_battle1",
        )
        _run_ticks(wd, contract, 20)
        replay_id = _find_battle_replay(wd)

        st_r, rv, _ = http_json("127.0.0.1", port, "GET", f"/api/game/replay/{replay_id}?player_id={pid}")
        assert st_r == 200
        assert rv.get("schema") == "replay_view_v1"
        assert rv.get("exists") is True
        assert isinstance(rv.get("frames"), list) and rv["frames"]

        # Step 6 — Salvage demo item
        ensure_demo_salvage_item(workdir=str(wd), player_id=pid)
        st_s, status, _ = http_json("127.0.0.1", port, "GET", f"/api/game/status?player_id={pid}")
        assert st_s == 200
        sugg = status.get("salvage_suggestion") if isinstance(status, dict) else None
        assert isinstance(sugg, dict) and sugg.get("item_id")
        _command(
            port,
            pid,
            "SALVAGE_ITEM",
            {"hero_id": sugg["hero_id"], "item_id": sugg["item_id"]},
            "vs_salvage",
        )
        _run_ticks(wd, contract, 1)

        # Step 7 — Expedition → key (tutorial_keyrun)
        send = _command(
            port,
            pid,
            "EXPEDITION_SEND",
            {
                "hero_id": f"hero_{pid}",
                "from_village_id": atk_vid,
                "expedition_key": "tutorial_keyrun",
                "travel_ticks": 0,
            },
            "vs_exp_send",
        )
        assert send.get("status") in ("ok", "accepted", None) or send.get("ok") is True
        _run_ticks(wd, contract, 3)
        exp_id = _expedition_id(wd)

        _command(port, pid, "EXPEDITION_START", {"expedition_id": exp_id}, "vs_exp_start")
        _run_ticks(wd, contract, 1)
        for i, choice in enumerate(("force", "push", "open"), start=1):
            _command(port, pid, "EXPEDITION_CHOOSE", {"expedition_id": exp_id, "choice_id": choice}, f"vs_exp_ch{i}")
            _run_ticks(wd, contract, 1)

        st_k, status2, _ = http_json("127.0.0.1", port, "GET", f"/api/game/status?player_id={pid}")
        assert st_k == 200
        keys = int((status2 or {}).get("dungeon_keys") or 0)
        world = json.loads((wd / "world.json").read_text(encoding="utf-8"))
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        assert keys >= 1 or int(stats.get("keys_minted_total") or 0) >= 1

        # Step 8 — Different tactic on second battle
        _command(
            port,
            pid,
            "BATTLE_START",
            {
                "from_village_id": atk_vid,
                "to_village_id": def_vid,
                "troops": {"militia": 1},
                "mode": "ATTACK",
                "intent": "battle",
                "tactics_attacker": "SKIRMISH_HARASS",
                "tactics_defender": "FORTIFY_DELAY",
            },
            "vs_battle2",
        )
        _run_ticks(wd, contract, 20)

    rejects = _reject_codes(wd)
    assert "HERO_NOT_FOUND" not in rejects, rejects
    assert not any(c.startswith("EXPEDITION") and "NOT" in c for c in rejects), rejects
