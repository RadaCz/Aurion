"""CONTRACT art. 8 — the research quest must count the research players finish.

Same defect family as the expedition (see
test_contract_art6_expedition_quest_counts_real_run_v1): write and read are two
different stores, so a completed action counts as zero.

RESEARCH_START with payload {tech_id} — the shape the UI's doResearchStart sends,
and therefore the shape the guided rail sends — routes to the LEGACY
player-scoped store (game/alpha/research.py, research.json). But
RESEARCH_COMPLETED reads `village.research_done` (quests_v1.py:334-338), the
village-scoped list, which that path never touches.

status_cli already carries a comment about this split: it projects the legacy
*active* record so the tree shows progress. The quest condition was never given
the same treatment, so finishing a research still reads have=0.

Measured before the fix, driving the real commands:
    legacy store after RESEARCH_START -> {"active": {"tech_id": "economy_craft_artisan",
                                          "start_tick": 2, "end_tick": 8}}
    after end_tick                    -> completed contains the tech
    village.research_done             -> []          (never written)
    quest progress have               -> 0
    autoplayer                        -> 312 steps parked on t2_research

Pin: a player who finishes a research gets credit for it. The village-scoped
list keeps counting too — this widens the measurement, it does not move it.
"""

from __future__ import annotations

import json
import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
CONTRACT = str(REPO / "game" / "contracts" / "game_contract_v0.json")


def _prepare(wd: str) -> str:
    """Fresh world with a lab and resources; returns the village id."""
    from game.client_writer import write_command
    from game.mvp.tick_runner import init_workdir, run_tick

    init_workdir(wd, seed=1, season_length_ticks=1000)
    write_command(wd, "p1", "REGISTER",
                  {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    run_tick(wd, contract_path=CONTRACT)

    vpath = pathlib.Path(wd) / "villages.json"
    vdoc = json.loads(vpath.read_text(encoding="utf-8"))
    vid = next(k for k, v in (vdoc.get("villages") or {}).items()
               if str(v.get("owner_id") or "") == "p1")
    vdoc["villages"][vid]["buildings"] = {"farm": 3, "barracks": 1, "workshop": 1,
                                          "lab": 1, "warehouse": 3}
    vdoc["villages"][vid]["resources"] = {"wood": 5000, "clay": 5000,
                                          "iron": 5000, "food": 5000}
    vpath.write_text(json.dumps(vdoc, sort_keys=True) + "\n", encoding="utf-8")
    run_tick(wd, contract_path=CONTRACT)
    return vid


@pytest.mark.slow_io
def test_finished_research_counts_toward_the_quest_v1(tmp_path) -> None:
    from game.alpha.research import get_research_state
    from game.client_writer import write_command
    from game.mvp.quests_v1 import compute_player_quests
    from game.mvp.status_cli import _load_research_surface
    from game.mvp.tick_runner import run_tick

    wd = str(tmp_path)
    vid = _prepare(wd)

    def village() -> dict:
        doc = json.loads((tmp_path / "villages.json").read_text(encoding="utf-8"))
        return (doc.get("villages") or {}).get(vid) or {}

    surface, _active, _queue = _load_research_surface(
        tmp_path, village(), player_id="p1", tick=3)
    node = next((n for n in (surface.get("tree") or [])
                 if str(n.get("status") or "") == "available" and n.get("research_key")), None)
    assert node, f"premise broken — no available research node: {surface}"

    # Exactly the payload the UI (and therefore the guided rail) sends.
    write_command(wd, "p1", "RESEARCH_START", {"tech_id": str(node["research_key"])}, "r1")
    for _ in range(12):
        run_tick(wd, contract_path=CONTRACT)

    legacy = get_research_state(wd, "p1")
    completed = legacy.get("completed") if isinstance(legacy, dict) else []
    assert completed, (
        f"premise broken — the research never finished in the legacy store: {legacy}"
    )

    quests = compute_player_quests(wd, player_id="p1", questline="tutorial_vs1")
    quest = next((q for q in (quests.get("quests") or quests.get("items") or [])
                  if str(q.get("id") or "") == "t2_research"), None)
    assert quest is not None, "t2_research is not in the live chain"

    progress = quest.get("progress") or {}
    have = int(progress.get("have") or 0)
    assert have >= 1, (
        f"CONTRACT FAIL: the player finished a research and the quest still reads "
        f"have={have}. RESEARCH_COMPLETED reads village.research_done, which the "
        f"{{tech_id}} command path never writes — the quest is unsatisfiable by the "
        f"action the UI actually performs. legacy completed={completed}, "
        f"village.research_done={village().get('research_done')}, progress={progress}"
    )


@pytest.mark.slow_io
def test_village_scoped_research_still_counts_v1(tmp_path) -> None:
    """Widening the measurement must not stop counting village.research_done."""
    from game.mvp.quests_v1 import compute_player_quests

    wd = str(tmp_path)
    vid = _prepare(wd)
    vpath = tmp_path / "villages.json"
    vdoc = json.loads(vpath.read_text(encoding="utf-8"))
    vdoc["villages"][vid]["research_done"] = ["some_village_scoped_tech"]
    vpath.write_text(json.dumps(vdoc, sort_keys=True) + "\n", encoding="utf-8")

    quests = compute_player_quests(wd, player_id="p1", questline="tutorial_vs1")
    quest = next((q for q in (quests.get("quests") or quests.get("items") or [])
                  if str(q.get("id") or "") == "t2_research"), None)
    assert quest is not None
    have = int((quest.get("progress") or {}).get("have") or 0)
    assert have >= 1, f"the village-scoped list stopped counting: {quest.get('progress')}"
