"""Immersion v6 — village juice, replay chain, terrain art."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    p = WEB / rel
    assert p.is_file(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


def test_village_juice():
    js = _read("js/village_juice.js")
    village = _read("js/village.js")
    css = _read("play-travian.css")
    html = _read("play.html")
    assert "mountVillageJuice" in js
    assert "prod-floater" in css
    assert "mountVillageJuice" in village
    assert "village_juice.js" in html


def test_replay_loot_chain():
    combat = _read("js/combat.js")
    assert "promptPostReplayLoot" in combat
    assert "loot-chain-modal" in combat
    assert "replay-token-shake" in combat
    assert "frames.length>1" in combat


def test_gear_chip_priority():
    chip = _read("js/next_action_chip.js")
    assert "craft_suggestion" in chip
    assert 'kind:"gear"' in chip


def test_terrain_svg_assets():
    css = _read("play-premium.css")
    for name in ("plains", "forest", "hills", "lake", "mountains", "desert"):
        assert (WEB / f"assets/ui/terrain_{name}.svg").is_file()
        assert f"terrain_{name}.svg" in css


def test_version_v676():
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "v708"
    assert "v708" in _read("play.html") or "v706" in _read("play.html")
    assert (ROOT / "versions" / "archive" / "AURION_VERSION_V680.txt").is_file()
