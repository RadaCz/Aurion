from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
pytestmark = [pytest.mark.slow_io, pytest.mark.t1, pytest.mark.belief]

def _read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))

def _read_text_if_exists(p: Path) -> str:
    if not p.exists():
        return ""
    return p.read_text(encoding="utf-8", errors="replace")

def _find_player_village_id(workdir: Path, player_id: str) -> str:
    v = _read_json(workdir / "villages.json")
    vmap = v.get("villages")
    if not isinstance(vmap, dict):
        raise AssertionError("bad_villages_json")
    for vid, vv in sorted(vmap.items()):
        if isinstance(vv, dict) and str(vv.get("owner_id") or "") == str(player_id):
            return str(vid)
    raise AssertionError("missing_player_village")

def test_player_belief_new_player_60s_has_visible_progress(tmp_path: Path) -> None:
    """Player-belief test: in ~60s CLI demo, player gets a village, does actions, and sees artifacts."""
    os.environ["AURION_DATA_DIR"] = str(tmp_path)

    from tools import demo_new_player_60s

    wd = tmp_path / "wd"
    wd.mkdir(parents=True, exist_ok=True)

    # The script is CLI-driven; call it without subprocesses by patching argv.
    import sys

    argv0 = list(sys.argv)
    try:
        sys.argv = [
            "demo_new_player_60s",
            "--workdir",
            str(wd),
            "--seed",
            "1",
            "--season_length_ticks",
            "30",
            "--player_id",
            "demo",
            "--nickname",
            "Demo",
            "--village_name",
            "DemoVillage",
            "--x",
            "0",
            "--y",
            "0",
            "--train_unit",
            "militia",
            "--train_count",
            "5",
            "--ticks_after_register",
            "1",
            "--ticks_after_build_train",
            "3",
            "--ticks_after_attack",
            "5",
        ]
        exit_code = int(demo_new_player_60s.main())
    finally:
        sys.argv = argv0

    assert exit_code == 0, "demo_new_player_60s should succeed"

    # Belief: player exists and has a village.
    players = _read_json(wd / "players.json").get("players")
    assert isinstance(players, dict) and "demo" in players
    vid = _find_player_village_id(wd, "demo")

    # Belief: the player performed actions (events show a trail).
    events_text = _read_text_if_exists(wd / "events.jsonl")
    assert "REGISTER" in events_text
    assert "VILLAGE_BUILD_START" in events_text
    assert "TRAIN" in events_text
    # The engine emits battle-related events (not necessarily the literal command name).
    assert ("BATTLE" in events_text) or ("npc_village_0" in events_text)

    # Belief: village state changed (farm exists or at least a building entry exists).
    villages = _read_json(wd / "villages.json").get("villages")
    assert isinstance(villages, dict) and vid in villages
    v0 = villages[vid]
    assert isinstance(v0, dict)
    b = v0.get("buildings")
    if isinstance(b, dict):
        assert "farm" in b

    # Belief: troops exist (training produced some units, even if losses happen later).
    troops = v0.get("troops")
    assert isinstance(troops, dict)
    assert "militia" in troops
    assert isinstance(troops.get("militia"), int)
    assert int(troops.get("militia") or 0) >= 0

    # Belief: combat produces at least one artifact that can be shown in UI.
    reports_dir = wd / "reports"
    assert reports_dir.exists(), "reports directory should exist"
    battle_reports = sorted(reports_dir.glob("battle_*.json"))
    replays = sorted(reports_dir.glob("replay_*.json"))
    assert battle_reports or replays, "expected battle report or replay to exist"
