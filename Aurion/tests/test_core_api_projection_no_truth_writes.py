from __future__ import annotations
import pytest

pytestmark = [pytest.mark.api]

from pathlib import Path

def test_game_api_does_not_write_truth_files_directly() -> None:
    """API must be projection + command ingestion only.

    This test is intentionally narrow and concrete: it prevents regressions where
    the HTTP layer writes to truth JSON files (e.g. heroes.json, expeditions.json)
    instead of enqueueing commands.
    """

    p = Path("clients/game_api/service.py")
    src = p.read_text(encoding="utf-8")

    import re

    # Explicit past regressions: API directly mutating truth jsons.
    # Allow reading these files; forbid writes to them.
    forbidden_write_targets = [
        "heroes.json",
        "expeditions.json",
        "players.json",
        "villages.json",
        "world.json",
        "market.json",
        "dungeons.json",
        "quests.json",
        "alliances.json",
    ]

    for fname in forbidden_write_targets:
        # Any of: Path(workdir)/"file" ... .write_text(
        pat = re.compile(rf"Path\(workdir\)\s*/\s*\"{re.escape(fname)}\"[\s\S]{{0,240}}?\.write_text\(")
        assert not pat.search(src), f"API must not write to truth file via write_text: {fname}"

    # Generic: forbid any `.write_text(` that is clearly tied to a resolved `workdir`.
    # (dev balance/profile writes are env-based paths, not workdir).
    bad = []
    for i, line in enumerate(src.splitlines(), start=1):
        if ".write_text(" in line and "workdir" in line:
            bad.append((i, line.strip()))
    assert not bad, f"API must not write_text workdir-derived files: {bad[:3]}"
