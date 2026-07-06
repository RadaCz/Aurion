from __future__ import annotations

import tempfile
from pathlib import Path

from game.mvp.hud_v1 import build_hud_response_v1
from game.mvp.tick_runner import init_workdir


def test_economy_pressure_fields_present_v1() -> None:
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d) / 'w'
        init_workdir(str(wd), seed=1, season_length_ticks=30)
        doc = build_hud_response_v1(workdir=str(wd), player_id='p1')
        ep = doc.get('economy_pressure')
        assert isinstance(ep, dict)
        assert 'cap_pressure_pct' in ep
        assert 'upkeep_pressure_pct' in ep
        assert 'overflow_losses' in ep
        assert 'overflow_losses_total' in ep
        assert 'warehouse_overflow_warning' in ep
        assert 'army_starving_badge' in ep
