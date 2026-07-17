"""CONTRACT arts. 5/9/10 — a won first raid must unlock Act 2 AT RESOLUTION.

Contract: universal standard 2 (every action has an immediate visible
effect) + articles 9/10 (market/season are reachable by playing).

Playtester CONTRACT AUDIT 2026-07-16 (iteration 2), blocks-loop finding 2:
after a WON raid, `content_arc.stats.raids_won` flashed 1 and reverted to 0,
`first_combat_done` stayed false for minutes — Act 1 suppression (market /
alliance / season_meta) never lifted during the audit window.

Two root causes, both pinned here:

1. Win crediting was LAZY: `apply_npc_reward_if_needed` (increments
   `npc_tier1_wins` -> `t2_npc_win` -> `quest_rail.first_combat_done` ->
   Act 2) ran only when a client happened to GET /reports/recent. On the
   live launcher the credit landed 4m15s (~85 ticks) after the battle.
   Fix: tick_runner credits at BATTLE_RESOLVE time (idempotent by
   event_id; the reports-route hook stays as a no-op back-stop).

2. `content_arc.stats.raids_won` was computed by scanning the ROLLING
   player_feed — when the victory scrolled out of the feed window the
   counter reverted to 0. Fix: build_content_arc takes the durable
   player_stats.json win counter and never reports less than it.

NOTE: this supersedes the lazy-crediting mechanism pinned by
test_npc_win_credits_quest_v1 (v661.1), whose `== 0` pre-poll assertion
encoded the mechanism, not the product decision. Recorded in DECISIONS.md.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir, run_tick

from tests._helpers.game_api_server import start_game_api_server
from tests._helpers.http_client import http_json


def _npc_tier1_wins(wd: Path, pid: str) -> int:
    p = wd / "player_stats.json"
    if not p.exists():
        return 0
    d = json.loads(p.read_text(encoding="utf-8"))
    rec = (d.get("players") or {}).get(pid) or {}
    return int(rec.get("npc_tier1_wins") or 0)


def test_won_raid_unlocks_act2_at_resolution_v1(tmp_path, monkeypatch):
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

        tick(2)  # REGISTER -> village spawn
        post("/api/game/quick/train?unit=militia&n=6", {})
        tick(12)

        vmap = json.loads((wd / "villages.json").read_text(encoding="utf-8"))["villages"]
        npc = vmap["npc_village_0"]
        post("/api/game/quick/raid", {"x": int(npc["x"]), "y": int(npc["y"])})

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

        # CONTRACT: the credit exists the moment the battle resolved — no
        # /reports/recent poll happened in this test.
        assert _npc_tier1_wins(wd, pid) == 1, (
            "CONTRACT std.2 FAIL: won raid not credited at resolution time — "
            "npc_tier1_wins stays 0 until a client happens to poll "
            "/reports/recent (Act 1 never ends for a player who does not "
            "open Reports)."
        )

        # The camp refill must survive the tick's own villages.json persist
        # (in-memory doc mutation, not a racing file write).
        npc_after = json.loads((wd / "villages.json").read_text(encoding="utf-8"))["villages"]["npc_village_0"]
        defenders = sum(int(v or 0) for v in (npc_after.get("troops") or {}).values())
        assert defenders > 0, "camp not refilled after a resolution-time credit"

        # And the whole arc unlock is visible on the status surface the play
        # client renders from — same request, no other endpoint touched.
        st, status, _h = http_json(
            "127.0.0.1", port, "GET", f"/api/game/status?player_id={pid}"
        )
        assert st == 200
        arc = status.get("content_arc") if isinstance(status, dict) else {}
        stats = (arc or {}).get("stats") or {}
        assert bool(stats.get("first_combat_done")) is True, (
            f"CONTRACT arts.9/10 FAIL: first_combat_done still false after a "
            f"resolved won raid (arc={arc!r})."
        )
        assert int(arc.get("act") or 0) >= 2, (
            f"CONTRACT arts.9/10 FAIL: Act 1 did not end after first combat "
            f"(arc={arc!r}) — market/alliance/season stay suppressed."
        )
        assert "market" not in (arc.get("suppress_ui") or []), (
            f"CONTRACT art.9 FAIL: market still suppressed after first combat "
            f"(suppress_ui={arc.get('suppress_ui')!r})."
        )

        # Back-stop stays idempotent: a reports poll must not double-credit.
        http_json("127.0.0.1", port, "GET", "/api/game/reports/recent?limit=10")
        assert _npc_tier1_wins(wd, pid) == 1, "reports/recent double-credited a resolution-time win"


def test_content_arc_raids_won_never_reverts_v1():
    """stats.raids_won must not report less than the durable win counter.

    Playtester evidence: raids_won flashed 1 (victory in feed) then reverted
    to 0 once the report scrolled out of the rolling feed window — the arc
    surface lied about a win that provably happened.
    """
    from game.mvp.content_arc_v1 import build_content_arc

    arc = build_content_arc(
        session_phase="",
        quest_rail={"first_combat_done": True},
        player_feed=[],  # victory already scrolled out of the feed window
        tiles_claimed=1,
        wins_durable=1,
    )
    stats = arc.get("stats") or {}
    assert int(stats.get("raids_won") or 0) >= 1, (
        f"CONTRACT std.4 FAIL: raids_won reverted to "
        f"{stats.get('raids_won')!r} although the durable player_stats "
        f"counter carries 1 win — the arc surface lies after the feed rolls."
    )
    assert int(arc.get("act") or 0) >= 2
