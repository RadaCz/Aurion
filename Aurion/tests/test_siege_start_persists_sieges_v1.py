"""Runtime regression: SIEGE_START must persist sieges.json (no UnboundLocalError).

This locks the fix for a function-local `from game.mvp.metrics import _write_json_atomic`
re-import inside the giant `apply_command` (game/mvp/tick_runner.py), which made
`_write_json_atomic` a function-local and shadowed the module-level import — so every
siege write-path (`_write_json_atomic(sieges_path, r.sieges)`) would raise
UnboundLocalError the moment a siege resolved. The static lint class (F823) is guarded
by tests/test_no_undefined_names_f821_v1.py; this is the runtime proof through the real
command + tick stack, since no other test exercised SIEGE_START.

Setup reuses the two-player battle fixture (atk at (0,0), def at (2,0) — within the
default siege_range of 3).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from game.client_writer import write_command
from game.mvp.tick_runner import run_tick
from tests.test_pvp_attack_creates_report_and_replay_link_v1 import (
    _find_village_id_by_owner,
    _setup_two_players_for_battle,
)

pytestmark = [pytest.mark.t1]


def _enable_siege(wd: Path) -> None:
    world_path = wd / "world.json"
    world = json.loads(world_path.read_text(encoding="utf-8"))
    params = world.get("params")
    if not isinstance(params, dict):
        params = {}
        world["params"] = params
    params["siege_enabled"] = 1
    world_path.write_text(json.dumps(world, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def test_siege_start_persists_sieges_json_v1(tmp_path, monkeypatch) -> None:
    wd, contract = _setup_two_players_for_battle(tmp_path, monkeypatch)
    _enable_siege(wd)

    defender_vid = _find_village_id_by_owner(workdir=wd, owner_id="def")
    write_command(
        str(wd),
        "atk",
        "SIEGE_START",
        {"defender_village_id": defender_vid},
        client_request_id="siege_start_1",
    )

    # Before the fix, applying this command crashed the tick with
    # UnboundLocalError at `_write_json_atomic(sieges_path, r.sieges)`.
    run_tick(str(wd), contract_path=contract)

    sieges_path = wd / "sieges.json"
    assert sieges_path.exists(), "SIEGE_START must persist sieges.json"
    doc = json.loads(sieges_path.read_text(encoding="utf-8"))
    sieges = doc.get("sieges")
    assert isinstance(sieges, dict) and sieges, f"expected a recorded siege, got: {doc}"
