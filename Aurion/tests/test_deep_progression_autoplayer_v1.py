"""Deep progression autoplayer CI guard (Phase E/F)."""

from pathlib import Path

import pytest

from tools.deep_progression_autoplayer_v1 import classify, run_autoplayer, second_loop_metrics

pytestmark = [pytest.mark.gate]


def test_deep_progression_autoplayer_passes(tmp_path: Path):
    doc = run_autoplayer(workdir=tmp_path / "dp", max_steps=90)
    verdict, ok = classify(doc.get("metrics") or {})
    m = doc.get("metrics") or {}
    assert ok, f"{verdict}: {doc.get('reason')} metrics={m}"
    assert m.get("idle_steps") == 0
    assert int(m.get("quests_advanced") or 0) >= 5
    assert int(m.get("rewards_claimed") or 0) >= 3
    sl = second_loop_metrics(m)
    assert "market_actions" in sl and "dungeon_actions" in sl
