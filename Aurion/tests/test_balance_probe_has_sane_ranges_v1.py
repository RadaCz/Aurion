from __future__ import annotations

from pathlib import Path

from tools.game_balance_probe import run_balance_probe


def test_balance_probe_has_sane_ranges_v1() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    rep = run_balance_probe(repo_root=repo_root, battles=100)

    assert rep.get("schema") == "balance_probe_v1"
    wr = rep.get("winrate_attacker")
    assert isinstance(wr, float)
    # Guard against degenerate baselines.
    assert 0.0 < wr < 1.0
    assert wr > 0.05
    assert wr < 0.95

    loot = rep.get("avg_loot_total")
    assert isinstance(loot, float)
    assert loot >= 0.0

    assert rep.get("loot_cap_exceeded") is False
    assert int(rep.get("max_loot_total") or 0) >= int(rep.get("min_loot_total") or 0)
    assert int(rep.get("max_casualties_total") or 0) >= int(rep.get("min_casualties_total") or 0)
