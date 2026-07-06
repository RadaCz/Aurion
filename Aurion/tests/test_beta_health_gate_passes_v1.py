from __future__ import annotations

import tempfile

from game.mvp.tick_runner import init_workdir
from tools.beta_health_gate import check_beta_health


def test_beta_health_gate_passes_v1() -> None:
    with tempfile.TemporaryDirectory() as td:
        init_workdir(td, seed=1, season_length_ticks=10)
        out = check_beta_health(td)
        assert out.get("ok") is True
