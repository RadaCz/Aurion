from __future__ import annotations

import tempfile
from pathlib import Path

from game.mvp.hud_v1 import build_hud_response_v1
from game.mvp.tick_runner import init_workdir


def test_hud_endpoint_is_deterministic_v1() -> None:
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d) / 'w'
        init_workdir(str(wd), seed=1, season_length_ticks=30)
        r1 = build_hud_response_v1(workdir=str(wd), player_id='p1')
        r2 = build_hud_response_v1(workdir=str(wd), player_id='p1')
        assert r1 == r2
        assert r1.get('schema') == 'hud_v1'
        assert isinstance(r1.get('economy_pressure'), dict)
