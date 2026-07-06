"""D1.3.1: ui/map_pois projection refresh after migration."""

from __future__ import annotations

import json
from pathlib import Path

from game.mvp.tick_runner import init_workdir
from game.world.map_content_migration_v1 import ensure_tier2_bridge_for_world

REPO = Path(__file__).resolve().parents[1]


def test_map_pois_contains_both_t2_after_ensure(tmp_path: Path) -> None:
    init_workdir(str(tmp_path), seed=1, season_length_ticks=30)
    assert ensure_tier2_bridge_for_world(str(tmp_path), map_radius=25) is False
    poi_file = tmp_path / "ui" / "map_pois_v1.json"
    assert poi_file.exists()
    doc = json.loads(poi_file.read_text(encoding="utf-8"))
    t2 = [p for p in doc.get("pois") or [] if int(p.get("tier") or 0) == 2]
    keys = {str(p.get("template_key") or "") for p in t2}
    assert "bandit_camp_01" in keys
    assert "shrine_01" in keys
    first = poi_file.read_bytes()
    assert ensure_tier2_bridge_for_world(str(tmp_path), map_radius=25) is True
    assert poi_file.read_bytes() == first
