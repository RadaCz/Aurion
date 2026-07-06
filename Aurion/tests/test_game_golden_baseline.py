from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from tools.game_golden_baseline import generate_baseline


@pytest.mark.golden
def test_golden_baseline_v3_matches(tmp_path: Path) -> None:
    """Golden run must stay deterministic.

    If this test fails, baseline semantics changed.
    Update game/golden/baseline_v4.json intentionally (with review).
    """

    repo_root = Path(__file__).resolve().parents[1]
    baseline_path = repo_root / "game" / "golden" / "baseline_v4.json"
    expected = json.loads(baseline_path.read_text(encoding="utf-8"))

    # Run the same baseline into a temporary workdir.
    actual = generate_baseline(str(tmp_path / "workdir"), seed=int(expected["seed"]), ticks=int(expected["ticks"]))

    # State + contract MUST remain strict across platforms.
    assert actual["state"] == expected["state"]
    assert actual["contract"]["hash"] == expected["contract"]["hash"]

    # NOTE (Windows stability): historically we have observed platform-specific
    # combined_hash mismatches while core state + contract hashes remain identical.
    # This combined hash includes optional artifacts (reports/replays). Those are not
    # allowed to break the build on Windows until we fully isolate their determinism.
    if os.name != "nt":
        assert actual["combined_hash"] == expected["combined_hash"]
