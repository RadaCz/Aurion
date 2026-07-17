"""Combat reward loop closes through the real service (v661.1).

Regression for a compounding bug that made the first-hour combat a NET LOSS:

  1. `reports/recent` globbed `*.json` and kept only the lexicographic tail, which silently
     EXCLUDED `battle_*.json` (they sort before the per-tick `production_*`/`spawn_*` reports).
     So combat results never surfaced in the feed AND were never credited.
  2. `apply_npc_reward_if_needed` (which increments `npc_tier1_wins` -> the `t2_npc_win` quest
     reward, and refills the camp) only ran on report endpoints the natural loop never reached.

Net effect: a player could WIN the first raid but get no quest reward and an un-refilled camp.

This test drives a real guest through build/train/raid against the (weak) starter NPC and asserts
that hitting `reports/recent` — the path the play client polls after combat — both SURFACES the
battle and CREDITS the win: `npc_tier1_wins` increments, the `t2_npc_win` quest completes, and the
camp is refilled (escalation). Crediting must be idempotent (repeat calls don't double-count).
"""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.quests_v1 import compute_player_quests

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _quest_done(wd: Path, pid: str, qid: str) -> bool:
    qr = compute_player_quests(str(wd), player_id=pid, questline="tutorial_v2")
    q = [x for x in (qr.get("quests") or []) if x.get("id") == qid]
    return bool(q and q[0].get("done") is True)


def _npc_tier1_wins(wd: Path, pid: str) -> int:
    p = wd / "player_stats.json"
    if not p.exists():
        return 0
    d = json.loads(p.read_text(encoding="utf-8"))
    rec = (d.get("players") or {}).get(pid) or {}
    return int(rec.get("npc_tier1_wins") or 0)


def test_npc_win_credits_quest_and_refills_camp(tmp_path, monkeypatch):
    monkeypatch.setenv("AURION_REQUIRE_TG_INITDATA", "0")
    monkeypatch.setenv("AURION_DEV_ALLOW_NO_AUTH", "1")

    wd = tmp_path / "w"
    wd.mkdir()
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    contract = str(Path("game") / "contracts" / "game_contract_v0.json")

    def tick(n: int = 1) -> None:
        for _ in range(int(n)):
            run_tick(str(wd), contract)

    _crid = {"n": 0}

    with start_game_api_server(workdir=str(wd)) as (_httpd, port):
        def post(path: str, body: dict) -> tuple[int, object]:
            _crid["n"] += 1
            b = dict(body)
            b["player_id"] = pid
            b["client_request_id"] = f"t_{_crid['n']}"
            st, obj, _h = http_json("127.0.0.1", port, "POST", path, body=b)
            return st, obj

        st, obj, _h = http_json("127.0.0.1", port, "POST", "/api/game/beta/start", body={"client": "web"})
        assert st == 200 and obj.get("ok") is True
        pid = str(obj.get("player_id") or "")
        assert pid.startswith("guest_")

        tick(2)  # process REGISTER -> spawn the player village

        # Train a small army that beats the (deliberately weak) starter camp, then let it complete.
        post("/api/game/quick/train?unit=militia&n=6", {})
        tick(12)

        # Raid the starter NPC at its real coordinates.
        vmap = json.loads((wd / "villages.json").read_text(encoding="utf-8"))["villages"]
        npc = vmap["npc_village_0"]
        post("/api/game/quick/raid", {"x": int(npc["x"]), "y": int(npc["y"])})

        # Advance until the battle resolves with the player winning.
        won = False
        for _ in range(25):
            tick(1)
            for p in sorted((wd / "reports").glob("battle_*.json")):
                r = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(r, dict) and r.get("winner") == "ATTACKER" and r.get("to") == "npc_village_0":
                    won = True
                    break
            if won:
                break
        assert won, "player never won against the weak starter NPC (balance regression?)"

        # CONTRACT std.2 (2026-07-17, supersedes the v661.1 lazy mechanism):
        # the win is credited AT RESOLUTION — before any report endpoint is
        # polled. The old `== 0` pre-poll assertion encoded the lazy
        # mechanism (credit only on /reports/recent), which left Act 1
        # suppression standing for minutes on the live launcher
        # (playtester iter-2 finding 2; see DECISIONS.md).
        assert _npc_tier1_wins(wd, pid) == 1
        assert _quest_done(wd, pid, "t2_npc_win") is True

        # reports/recent is what the play client polls after combat. It must SURFACE the battle
        # (candidate-selection fix) and stay an idempotent back-stop for crediting.
        st, rr, _h = http_json("127.0.0.1", port, "GET", "/api/game/reports/recent?limit=10")
        assert st == 200
        items = rr.get("items") if isinstance(rr, dict) else None
        assert isinstance(items, list)
        assert any(it.get("kind") == "battle" and it.get("winner") == "ATTACKER" for it in items), \
            "battle report excluded from reports/recent (candidate tail dropped battle_*.json)"

        # The win is now credited: stat incremented, quest complete, camp refilled.
        assert _npc_tier1_wins(wd, pid) >= 1
        assert _quest_done(wd, pid, "t2_npc_win") is True
        npc_after = json.loads((wd / "villages.json").read_text(encoding="utf-8"))["villages"]["npc_village_0"]
        defenders = sum(int(v or 0) for v in (npc_after.get("troops") or {}).values())
        assert defenders > 0, "camp not refilled after a win (no escalation)"

        # Idempotent: polling again must not double-credit.
        http_json("127.0.0.1", port, "GET", "/api/game/reports/recent?limit=10")
        assert _npc_tier1_wins(wd, pid) == 1

        def _resources() -> dict:
            vm = json.loads((wd / "villages.json").read_text(encoding="utf-8"))["villages"]
            pv = next(v for v in vm.values() if isinstance(v, dict) and v.get("owner_id") == pid)
            return {k: int((pv.get("resources") or {}).get(k) or 0) for k in ("wood", "clay", "iron", "food")}

        # First-blood reward (flag-gated) must also be idempotent on repeat report polls.
        monkeypatch.setenv("AURION_FIRST_BLOOD_REWARD", "1")
        before_fb = _resources()
        http_json("127.0.0.1", port, "GET", "/api/game/reports/recent?limit=10")
        after_fb = _resources()
        assert after_fb["wood"] >= before_fb["wood"]
        http_json("127.0.0.1", port, "GET", "/api/game/reports/recent?limit=10")
        assert _resources()["wood"] == after_fb["wood"], "first-blood double-grant on repeat poll"

        # --- the reward must be DELIVERED, not just shown as "done" ---
        before = _resources()
        st_c, claim = post("/api/game/quests/claim", {"quest_id": "t2_npc_win"})
        assert st_c == 200 and claim.get("ok") is True, claim
        tick(2)  # the grant is an in-tick CLAIM_REWARD command — advance to apply it
        after = _resources()
        # t2_npc_win reward = food 60 + iron 60 (iron has no upkeep -> exact lower bound holds).
        assert after["iron"] >= before["iron"] + 60, (before, after)
        assert after["food"] > before["food"], (before, after)

        # Quest is now claimed; claiming again must NOT grant a second reward.
        row = next(q for q in compute_player_quests(str(wd), player_id=pid, questline="tutorial_v2")["quests"]
                   if q["id"] == "t2_npc_win")
        assert row.get("claimed") is True
        guard = _resources()
        post("/api/game/quests/claim", {"quest_id": "t2_npc_win"})
        tick(2)
        # A second reward would add another +60 iron; only ~2 ticks of production (<60) is allowed.
        assert _resources()["iron"] < guard["iron"] + 60, "double-claim granted a second reward"

        # An UNCOMPLETED quest cannot be claimed (completion is enforced server-side).
        st_u, undone = post("/api/game/quests/claim", {"quest_id": "t2_create_market_offer"})
        assert st_u == 400 and undone.get("error") == "quest_not_complete", undone

        # The raw command path is blocked (no completion bypass).
        st_raw, raw = post("/api/game/command", {"type": "CLAIM_REWARD", "payload": {"quest_id": "t2_npc_win"}})
        assert st_raw == 403 and raw.get("error") == "use_quests_claim_endpoint", raw
