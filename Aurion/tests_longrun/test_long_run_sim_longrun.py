from __future__ import annotations

import pytest

pytestmark = pytest.mark.longrun

from tools.long_run_sim import run_sim


def test_long_run_sim_no_explosions(tmp_path) -> None:
    wd = tmp_path / "wd"
    res = run_sim(str(wd), ticks=200, seed=1)
    assert res["ok"] is True
