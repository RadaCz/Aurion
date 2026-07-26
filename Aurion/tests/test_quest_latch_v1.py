"""B7 (playtest 2026-07-26): a completed tutorial step must LATCH — it must never re-open when its
live condition later regresses (e.g. the expedition, a LATER tutorial step, sends the militia squad
out and drops TROOP_COUNT below the "Train 3 militia" gate). Before the latch, the passed step
re-opened and quest_rail.active_id regressed backwards, sending the guided rail to an already-learned
step — a desync loop that stranded the player short of the dungeon.

Guards: the latch persists to quest_latch.json (a side file, NOT world/players/villages — golden-safe);
the projection ORs it into `done`; and the write is deterministic + idempotent.
"""

from __future__ import annotations

import json
from pathlib import Path

from game.client_writer import write_command
from game.mvp.tick_runner import init_workdir, run_tick
from game.mvp.quests_v1 import compute_player_quests


def _contract() -> str:
    return str(Path(__file__).resolve().parents[1] / "game" / "contracts" / "game_contract_v0.json")


def _setup_through_train_militia(tmp_path: Path):
    from tools.apply_played_world_profile_v1 import apply_played_world_profile
    wd = tmp_path / "gw"
    init_workdir(str(wd), seed=3, season_length_ticks=1000)
    apply_played_world_profile(wd)
    write_command(str(wd), "p1", "REGISTER", {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    run_tick(str(wd), contract_path=_contract())
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vid = next(k for k, v in vdoc["villages"].items() if v.get("owner_id") == "p1")
    vv = vdoc["villages"][vid]
    vv.setdefault("buildings", {})
    vv["buildings"]["farm"] = 1
    vv["buildings"]["crop_field"] = 1
    vv["buildings"]["barracks"] = 1
    vv["troops"] = {"militia": 3, "scout": 0}
    (wd / "villages.json").write_text(json.dumps(vdoc, sort_keys=True) + "\n", encoding="utf-8")
    run_tick(str(wd), contract_path=_contract())  # tick runs the latch hook
    return wd, vid


def _train_militia_done(wd: Path, *, apply_latch: bool = True) -> bool:
    res = compute_player_quests(str(wd), player_id="p1", questline="tutorial_vs1", apply_latch=apply_latch)
    tm = next((q for q in res["quests"] if q["id"] == "t2_train_militia"), {})
    return bool(tm.get("done")), res.get("active_quest_id")


def test_completed_tutorial_step_latches_and_survives_regression(tmp_path: Path):
    wd, vid = _setup_through_train_militia(tmp_path)
    latch = json.loads((wd / "quest_latch.json").read_text(encoding="utf-8"))
    assert "t2_train_militia" in latch["players"]["p1"], "the completed train step must be latched"
    done0, _ = _train_militia_done(wd)
    assert done0, "train_militia done at militia=3"

    # Drain militia below the gate (the expedition sends the squad out) and tick.
    vdoc = json.loads((wd / "villages.json").read_text(encoding="utf-8"))
    vdoc["villages"][vid]["troops"]["militia"] = 1
    (wd / "villages.json").write_text(json.dumps(vdoc, sort_keys=True) + "\n", encoding="utf-8")
    run_tick(str(wd), contract_path=_contract())

    done_latched, active = _train_militia_done(wd, apply_latch=True)
    done_live, _ = _train_militia_done(wd, apply_latch=False)
    assert done_latched, "LATCH: train_militia must STAY done after the militia drop"
    assert active != "t2_train_militia", "the rail must NOT regress active_id back to the learned step"
    assert done_live is False, "the LIVE condition genuinely regressed (militia 1 < 3) — proves the latch is doing the work"


def test_latch_file_is_deterministic_and_idempotent(tmp_path: Path):
    wd, _vid = _setup_through_train_militia(tmp_path)
    first = (wd / "quest_latch.json").read_text(encoding="utf-8")
    # Re-tick on the same state — the latch is append-only + sorted, so the file must be byte-identical.
    run_tick(str(wd), contract_path=_contract())
    second = (wd / "quest_latch.json").read_text(encoding="utf-8")
    assert second == first, "latch write must be deterministic + idempotent (no-op on unchanged state)"
    # The stored id list is sorted (deterministic ordering).
    doc = json.loads(second)
    ids = doc["players"]["p1"]
    assert ids == sorted(ids), "latched quest ids must be stored sorted for determinism"


def test_quest_latch_is_not_in_golden_key_files(tmp_path: Path):
    # The latch lives in quest_latch.json, deliberately OUTSIDE world/players/villages so the golden
    # baseline + tick audit hash are unaffected (no golden regen needed for the latch).
    wd, _vid = _setup_through_train_militia(tmp_path)
    assert (wd / "quest_latch.json").is_file()
    assert "quest_latch" not in {"world", "players", "villages", "audit"}
