from __future__ import annotations

import json
from pathlib import Path


def test_season_reset_resets_per_season_world_stats(tmp_path: Path) -> None:
    """Season reset must zero per-season SSOT counters in world.stats.

    This guards "in-season accounting" metrics (keys/premium/abuse) from leaking
    across seasons.
    """

    from game.mvp.tick_runner import init_workdir
    from tools.season_reset_v1 import reset_season

    wd = tmp_path / "workdir"
    init_workdir(str(wd), seed=1, season_length_ticks=100)

    # Simulate a frozen world with non-zero counters.
    wpath = wd / "world.json"
    w = json.loads(wpath.read_text(encoding="utf-8"))
    w["frozen"] = True
    st = w.get("stats") if isinstance(w.get("stats"), dict) else {}
    if not isinstance(st, dict):
        st = {}
    st["keys_minted_total"] = 7
    st["keys_minted_by_tier"] = {"t2": 3}
    st["premium_fees_total"] = 11
    st["wash_trade_rejects_total"] = 5
    w["stats"] = st
    wpath.write_text(json.dumps(w, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

    rep = reset_season(workdir=str(wd), reason="test")
    assert rep.get("ok") is True

    w2 = json.loads((wd / "world.json").read_text(encoding="utf-8"))
    st2 = w2.get("stats") if isinstance(w2.get("stats"), dict) else {}
    assert int(st2.get("keys_minted_total") or 0) == 0
    assert (st2.get("keys_minted_by_tier") or {}) == {}
    assert int(st2.get("premium_fees_total") or 0) == 0
    assert int(st2.get("wash_trade_rejects_total") or 0) == 0
