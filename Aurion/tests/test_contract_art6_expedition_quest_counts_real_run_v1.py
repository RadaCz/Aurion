"""CONTRACT art. 6 — the expedition quest must count the expedition players run.

Found 2026-07-20 while wiring a one-click guided expedition for t2_dd_expedition.
The quest was unsatisfiable by ANY player action, for a reason no balance tweak
could fix: it measures a different surface than the Expedition Hall drives.

EXPEDITION_START routes by payload shape (tick_runner.py:8066-8090):

    payload {dd_mode: True, expedition_id}  -> dd_start_run  -> items carry node_id
    payload {expedition_id}                 -> template flow -> items carry expedition_key
    payload {x, y}                          -> session schema

The UI sends the middle one (expedition.js doExpeditionStart -> {expedition_id}),
so real runs produce items keyed by `expedition_key`/`owner_id` and NO `node_id`.
But DD_EXPEDITION_COMPLETED (quests_v1.py:429-450 and 805-825) counted only
items where `"node_id" in item` AND `player_id == pid` — neither of which a real
run produces. Its preferred source, world.stats.dd_expeditions_completed_total,
is never written by any production code (read in 4 places, written in 0).

Measured before the fix, driving the real commands end to end
(REGISTER -> HERO_CREATE -> EXPEDITION_SEND -> tick -> EXPEDITION_START -> CHOOSE):

    expeditions.json item -> status=RESOLVED, expedition_key=tutorial_keyrun,
                             owner_id=p1, node_id absent
    world.stats.dd_expeditions_completed_total -> None
    quest progress have -> 0        (a completed expedition counted as zero)

Pin: a player who actually completes an expedition gets credit for it. The
node_id/DD surface keeps counting too — this widens the measurement, it does not
move it.
"""

from __future__ import annotations

import json
import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
CONTRACT = str(REPO / "game" / "contracts" / "game_contract_v0.json")

TUTORIAL_KEY = "tutorial_keyrun"


def _drive_real_expedition(wd: str) -> dict:
    """Run the exact command sequence the Expedition Hall issues."""
    from game.client_writer import write_command
    from game.mvp.tick_runner import init_workdir, run_tick

    def tick() -> None:
        run_tick(wd, contract_path=CONTRACT)

    def load(name: str) -> dict:
        return json.loads((pathlib.Path(wd) / name).read_text(encoding="utf-8"))

    init_workdir(wd, seed=1, season_length_ticks=1000)
    write_command(wd, "p1", "REGISTER",
                  {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    tick()
    vid = next(k for k, v in load("villages.json")["villages"].items()
               if str(v.get("owner_id") or "") == "p1")

    write_command(wd, "p1", "HERO_CREATE", {}, "h1")
    tick()
    write_command(wd, "p1", "EXPEDITION_SEND",
                  {"hero_id": "hero_p1", "expedition_key": TUTORIAL_KEY,
                   "from_village_id": vid}, "s1")
    tick()
    tick()  # travel_ticks=1 -> ARRIVED

    eid = load("expeditions.json")["items"][0]["expedition_id"]
    # The UI's payload shape: {expedition_id}, no dd_mode.
    write_command(wd, "p1", "EXPEDITION_START", {"expedition_id": eid}, "st1")
    tick()

    template = json.loads((REPO / "game" / "content" / "expeditions"
                           / f"{TUTORIAL_KEY}.json").read_text(encoding="utf-8"))
    by_id = {s["id"]: s for s in template["steps"]}
    for n in range(10):
        item = load("expeditions.json")["items"][0]
        if str(item.get("phase") or "") != "NODE":
            break
        step = by_id.get(str(item.get("current_step_id") or ""))
        if not step:
            break
        write_command(wd, "p1", "EXPEDITION_CHOOSE",
                      {"expedition_id": eid, "choice_id": step["choices"][0]["id"]},
                      f"c{n}")
        tick()
    return load("expeditions.json")["items"][0]


@pytest.mark.slow_io
def test_completed_expedition_counts_toward_the_quest_v1(tmp_path) -> None:
    from game.mvp.quests_v1 import compute_player_quests

    wd = str(tmp_path)
    item = _drive_real_expedition(wd)

    # Guard the premise: this is a real, resolved run of the template surface.
    assert str(item.get("status") or "") == "RESOLVED", (
        f"premise broken — the expedition did not resolve: {item}"
    )
    assert "node_id" not in item, (
        "premise broken — the UI payload now produces a DD item; re-derive this test"
    )

    quests = compute_player_quests(wd, player_id="p1", questline="tutorial_vs1")
    items = quests.get("items") or quests.get("quests") or []
    quest = next((q for q in items if str(q.get("id") or "") == "t2_dd_expedition"), None)
    assert quest is not None, "t2_dd_expedition is not in the live chain"

    progress = quest.get("progress") or {}
    have = int(progress.get("have") or 0)
    assert have >= 1, (
        f"CONTRACT FAIL: the player completed an expedition end to end and the quest "
        f"still reads have={have}. t2_dd_expedition measures the DD surface "
        f"(node_id/player_id), which no player action produces — the quest is "
        f"unsatisfiable, not merely hard. progress={progress}"
    )


@pytest.mark.slow_io
def test_dd_surface_still_counts_v1(tmp_path) -> None:
    """Widening the measurement must not stop counting the DD surface."""
    from game.mvp.quests_v1 import compute_player_quests
    from game.mvp.tick_runner import init_workdir

    wd = pathlib.Path(tmp_path)
    init_workdir(str(wd), seed=1, season_length_ticks=1000)
    from game.client_writer import write_command
    from game.mvp.tick_runner import run_tick
    write_command(str(wd), "p1", "REGISTER",
                  {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    run_tick(str(wd), contract_path=CONTRACT)

    (wd / "expeditions.json").write_text(json.dumps({
        "schema": "expeditions_v1",
        "items": [{"expedition_id": "dd1", "status": "RESOLVED",
                   "node_id": "n1", "player_id": "p1"}],
        "sessions": {},
    }, sort_keys=True) + "\n", encoding="utf-8")

    quests = compute_player_quests(str(wd), player_id="p1", questline="tutorial_vs1")
    items = quests.get("items") or quests.get("quests") or []
    quest = next((q for q in items if str(q.get("id") or "") == "t2_dd_expedition"), None)
    assert quest is not None
    have = int((quest.get("progress") or {}).get("have") or 0)
    assert have >= 1, f"the DD (node_id) surface stopped counting: {quest.get('progress')}"
