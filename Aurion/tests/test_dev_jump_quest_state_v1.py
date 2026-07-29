"""LOCK (Phase C8, 2026-07-29): dev jump-state helper must

  1. mark every tutorial questline id as claimed for the target player,
  2. bump npc_tier1_wins so first_combat_done carries over into depths,
  3. be idempotent (running twice is a no-op),
  4. refuse to run inside a prod-shaped workdir (safety net),
  5. refuse to run inside the repo root (the engine also refuses),
  6. leave OTHER players' state untouched (single-player scope).

The helper is dev-scaffold; its only writes are into two JSON files the
engine already reads (players.json, player_stats.json). No engine change
should be required to exercise it.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest


def _read(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def test_marks_every_tutorial_id_as_claimed_v1(tmp_path) -> None:
    from tools.dev_jump_quest_state import mark_tutorial_all_complete, TUTORIAL_QUEST_IDS
    changed = mark_tutorial_all_complete(tmp_path, player_id="p1")
    players_doc = _read(tmp_path / "players.json")
    claimed = players_doc["players"]["p1"]["claimed_quests"]
    assert set(claimed) == set(TUTORIAL_QUEST_IDS), (
        f"claimed_quests missing ids: {set(TUTORIAL_QUEST_IDS) - set(claimed)}, "
        f"extra ids: {set(claimed) - set(TUTORIAL_QUEST_IDS)}"
    )
    assert changed["claimed_quests_added"] == sorted(TUTORIAL_QUEST_IDS)


def test_tutorial_ids_cover_both_shipped_questlines_v1() -> None:
    # The helper unions tutorial_questline_vs1.json AND tutorial_questline_v2.json
    # so it works regardless of which questline resolve_player_questline picks.
    # A content drop that adds a new tutorial id must land here too — pin the
    # union against the JSON directly.
    from tools.dev_jump_quest_state import TUTORIAL_QUEST_IDS
    from pathlib import Path as _P
    root = _P(__file__).resolve().parents[1]
    expected: set[str] = set()
    for fn in ("tutorial_questline_vs1.json", "tutorial_questline_v2.json"):
        doc = json.loads((root / "game" / "content" / "quests" / fn).read_text(encoding="utf-8"))
        for ql in doc["questlines"].values():
            for q in ql["quests"]:
                expected.add(q["id"])
    missing = expected - set(TUTORIAL_QUEST_IDS)
    assert not missing, (
        f"TUTORIAL_QUEST_IDS missing shipped quests: {sorted(missing)} — "
        f"the helper would leave them not-claimed, so all_complete would never fire."
    )


def test_seeds_npc_tier1_wins_at_or_above_requested_v1(tmp_path) -> None:
    from tools.dev_jump_quest_state import mark_tutorial_all_complete
    mark_tutorial_all_complete(tmp_path, player_id="p1", npc_wins=3)
    stats = _read(tmp_path / "player_stats.json")
    assert stats["players"]["p1"]["npc_tier1_wins"] == 3


def test_idempotent_running_twice_is_a_noop_v1(tmp_path) -> None:
    from tools.dev_jump_quest_state import mark_tutorial_all_complete, TUTORIAL_QUEST_IDS
    first = mark_tutorial_all_complete(tmp_path, player_id="p1", npc_wins=3)
    # The helper unions BOTH tutorial questlines (vs1 = 19, v2 = 25, some
    # ids overlap), so the count depends on the shipped content — pin
    # against the source of truth, not a hardcoded number.
    assert len(first["claimed_quests_added"]) == len(TUTORIAL_QUEST_IDS)
    assert len(TUTORIAL_QUEST_IDS) >= 19, "tutorial content must define at least 19 quests"
    # Second run: no new ids appended (already there), npc_wins stays at max.
    second = mark_tutorial_all_complete(tmp_path, player_id="p1", npc_wins=1)
    assert second["claimed_quests_added"] == []
    assert second["npc_tier1_wins"]["after"] == 3, (
        "second run must not lower npc_tier1_wins — took max, not overwrite"
    )


def test_refuses_prod_shaped_workdir_v1(tmp_path) -> None:
    from tools.dev_jump_quest_state import mark_tutorial_all_complete
    prod_wd = tmp_path / "aurion_prod_workdir"
    prod_wd.mkdir()
    with pytest.raises(SystemExit) as exc:
        mark_tutorial_all_complete(prod_wd, player_id="p1")
    assert "prod" in str(exc.value).lower()


def test_refuses_workdir_inside_repo_root_v1(tmp_path) -> None:
    from tools.dev_jump_quest_state import mark_tutorial_all_complete
    # The repo root is parents[1] of tools/dev_jump_quest_state.py.
    from tools import dev_jump_quest_state as mod
    repo_root = Path(mod.__file__).resolve().parents[1]
    inside = repo_root / "reports" / "dev_jump_test_workdir"
    inside.mkdir(parents=True, exist_ok=True)
    try:
        with pytest.raises(SystemExit) as exc:
            mark_tutorial_all_complete(inside, player_id="p1")
        assert "repo root" in str(exc.value).lower()
    finally:
        # Clean up the dir we created (empty).
        try:
            inside.rmdir()
        except OSError:
            pass


def test_other_players_state_is_untouched_v1(tmp_path) -> None:
    from tools.dev_jump_quest_state import mark_tutorial_all_complete
    # Pre-seed a second player with existing state.
    (tmp_path / "players.json").write_text(json.dumps({
        "schema": "players_v1",
        "players": {
            "p_other": {"claimed_quests": ["t2_found_village"], "custom_field": 42},
        },
    }), encoding="utf-8")
    mark_tutorial_all_complete(tmp_path, player_id="p1")
    doc = _read(tmp_path / "players.json")
    assert doc["players"]["p_other"]["claimed_quests"] == ["t2_found_village"], \
        "helper touched another player's claimed_quests"
    assert doc["players"]["p_other"]["custom_field"] == 42, \
        "helper wiped another player's custom fields"


def test_produces_all_complete_via_engine_v1(tmp_path) -> None:
    # END-TO-END pin: after the helper runs on a workdir that has a village
    # (the real smoke path — the player has already bootstrapped through
    # beta/start), compute_player_quests reports all_complete AND
    # first_combat_done, so status_cli swaps the rail to depths_v1 and
    # carries the first_combat_done flag over.
    #
    # NPC_WINS evaluation short-circuits to False when `owned is None`
    # (quests_v1.py line 769-770), so the test also seeds a minimal
    # village — a helper that only touched player state would produce
    # all_complete=True but first_combat_done=False in an empty workdir.
    (tmp_path / "villages.json").write_text(json.dumps({
        "schema": "villages_v1",
        "villages": {
            "v_001": {
                "id": "v_001", "owner_id": "p1",
                "buildings": {"farm": 1}, "troops": {"militia": 3},
                "x": 0, "y": 0,
            },
        },
    }, sort_keys=True) + "\n", encoding="utf-8")
    from tools.dev_jump_quest_state import mark_tutorial_all_complete
    from game.mvp.quests_v1 import build_quest_rail
    mark_tutorial_all_complete(tmp_path, player_id="p1", npc_wins=3)
    rail = build_quest_rail(str(tmp_path), player_id="p1", questline="tutorial_vs1")
    assert rail.get("all_complete") is True, rail
    assert rail.get("first_combat_done") is True, rail
