"""Expedition ENCOUNTER losses must not crash the tick (art. 6).

Found 2026-07-18 while making the expedition reachable from the guided flow
(player_flow audit slice). The autoplayer's first real expedition killed the
whole tick:

    AttributeError: 'int' object has no attribute 'to_integral_value'
    tick_runner.py:9786  in apply_command (EXPEDITION -> ENCOUNTER branch)

The expression had a misplaced closing paren:

    int(Decimal(cur) * Decimal(str(loss_pct))).to_integral_value(rounding=ROUND_CEILING)
    #   ^ int() binds first, so .to_integral_value() is called on an int

so it raised EVERY time that branch executed. It survived unnoticed only
because the expedition was unreachable from the guided path — and a raised
exception inside apply_command takes down the tick for the whole world, not
just the acting player.

Pin: an expedition that returns an ENCOUNTER with losses applies a
ceiling-rounded militia loss and the tick completes.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
CONTRACT = str(REPO / "game" / "contracts" / "game_contract_v0.json")


@pytest.mark.slow_io
def test_expedition_encounter_applies_loss_without_crashing_v1(tmp_path: Path, monkeypatch) -> None:
    from game.client_writer import write_command
    from game.mvp import pve
    from game.mvp.tick_runner import init_workdir, run_tick

    init_workdir(str(tmp_path), seed=1, season_length_ticks=1000)
    write_command(str(tmp_path), "p1", "REGISTER",
                  {"nickname": "P", "village_name": "V", "x": 0, "y": 0}, "reg")
    run_tick(str(tmp_path), contract_path=CONTRACT)

    vdoc = json.loads((tmp_path / "villages.json").read_text(encoding="utf-8"))
    vid = next(k for k, v in (vdoc.get("villages") or {}).items()
               if isinstance(v, dict) and str(v.get("owner_id") or "") == "p1")
    vdoc["villages"][vid]["troops"] = {"militia": 10}
    (tmp_path / "villages.json").write_text(json.dumps(vdoc, sort_keys=True) + "\n", encoding="utf-8")

    # Force the ENCOUNTER branch deterministically: 10 militia, 25% loss -> ceil(2.5) = 3.
    monkeypatch.setattr(
        pve, "expedition_outcome",
        lambda *a, **k: {"type": "ENCOUNTER", "loss_pct": 0.25, "text": "ambush"},
    )

    write_command(str(tmp_path), "p1", "EXPEDITION", {}, "exp1")
    # Before the fix this raised AttributeError and killed the tick.
    run_tick(str(tmp_path), contract_path=CONTRACT)

    after = json.loads((tmp_path / "villages.json").read_text(encoding="utf-8"))
    militia = int(((after.get("villages") or {}).get(vid) or {}).get("troops", {}).get("militia", 0) or 0)
    assert militia == 7, (
        f"expedition ENCOUNTER must apply a ceiling-rounded loss (10 - ceil(10*0.25)=3 -> 7), "
        f"got militia={militia}"
    )
