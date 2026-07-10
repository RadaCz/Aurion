"""v699 — village visual growth static gate."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def test_construction_site_and_level_classes():
    village = (WEB / "js" / "village.js").read_text(encoding="utf-8")
    assert "village-construction-site" in village
    assert "construction-workers" in village
    assert "field-node-lv-" in village


def test_ui_language_consistency_keys():
    # v711 update (owner brief): building.market was a PHANTOM building name
    # (never in the canonical catalog) and is gone (178b47e) — a REAL building
    # key anchors the CS-coverage intent instead;
    # test_no_phantom_buildings_v1 owns the phantom rule itself.
    cs = (WEB / "i18n" / "cs.js").read_text(encoding="utf-8")
    assert "building.workshop" in cs
    assert "buildQueue.title" in cs
    assert "Reports" not in cs or '"reports.title"' in cs
