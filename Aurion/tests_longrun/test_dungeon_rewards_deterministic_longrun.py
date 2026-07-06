from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_dungeon_v1_rewards_and_losses import _prep_workdir, _run_dungeon_to_resolve


@pytest.mark.longrun
@pytest.mark.determinism
def test_dungeon_deterministic_same_seed_same_loot(tmp_path: Path) -> None:
    """Longrun determinism check.

    Policy: this stays outside the default lane to keep runtime stable.
    """

    wd1 = _prep_workdir(tmp_path / "w1")
    wd2 = _prep_workdir(tmp_path / "w2")
    r1 = _run_dungeon_to_resolve(wd1)
    r2 = _run_dungeon_to_resolve(wd2)
    assert r1["report"]["loot"] == r2["report"]["loot"]
    assert r1["report"]["items"] == r2["report"]["items"]
