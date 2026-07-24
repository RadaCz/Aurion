"""v715 — the Expedition hall shows real offers, not "An expedition awaits".

Verify-first corrections to the brief: dd_expeditions_v1.json is the node
graph of ONE adventure — the real catalog is
game/content/expeditions/index.json (15 offers: key/title/difficulty/tags)
already served read-only by /api/game/expedition_templates, and the
per-key template files carry travel_ticks + success rewards (loot, xp,
key drops). Contract:
  - a new catalog module enriches the index with travel_ticks and an
    honest reward summary straight from the content files (nothing the
    content lacks is invented); the route delegates to it (monolith gets
    the dispatch only);
  - the hall renders offer cards from that catalog: title, duration,
    difficulty-as-risk label, reward chips; ONE gold send CTA for the
    selected offer; commander status on top; the dormant awaken gate
    stays; the keys-held chip stays live.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_catalog_module_enriches_from_content_only():
    from clients.game_api.expedition_catalog import build_expedition_catalog

    doc = build_expedition_catalog(repo_root=ROOT)
    items = doc["items"]
    idx = json.loads((ROOT / "game" / "content" / "expeditions" / "index.json")
                     .read_text(encoding="utf-8"))["items"]
    assert len(items) == len(idx) and len(items) >= 10
    by_key = {it["key"]: it for it in items}
    r1 = by_key["ruins_01"]
    src = json.loads((ROOT / "game" / "content" / "expeditions" / "ruins_01.json")
                     .read_text(encoding="utf-8"))
    assert r1["travel_ticks"] == int(src["travel_ticks"]), "duration comes from content"
    assert r1["reward"]["loot"] == src["rewards"]["success"]["loot"]
    assert r1["reward"]["xp"] == int(src["rewards"]["success"]["xp"])
    # a key reward is only claimed when the content actually has one
    tut = by_key["tutorial_keyrun"]
    assert tut["reward"]["key"] is True, "tutorial drops key/dungeon_t1 in content"
    assert isinstance(r1["reward"]["key"], bool)


def test_route_delegates_to_the_module():
    svc = (ROOT / "clients" / "game_api" / "service.py").read_text(encoding="utf-8")
    assert "build_expedition_catalog" in svc, "monolith gets the dispatch, not the logic"


def test_hall_renders_offer_cards_from_catalog():
    js = _read("js/expedition.js")
    assert "ensureExpeditionCatalog" in js, "catalog fetched once and cached"
    assert "expedition_templates" in js
    assert "expedition-offer-card" in js, "offers render as cards"
    hall = js.split("function expeditionHallBodyHtml", 1)[1].split("\nfunction ", 1)[0]
    assert "expedition-offer" in hall
    assert hall.count("btn gold") <= 1, "one gold primary CTA in the hall"


def test_commander_status_and_dormant_gate():
    js = _read("js/expedition.js")
    hall = js.split("function expeditionHallBodyHtml", 1)[1].split("\nfunction ", 1)[0]
    assert "expedition-hall-commander" in hall, "commander status renders on top"
    assert "expedition-hall-awaken" in hall, "dormant keeps the clean awaken gate"
    assert "expedition-hall-reward" in hall, "keys-held chip stays"


def test_offer_i18n_keys_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("expedition.offerDuration", "expedition.riskLow", "expedition.riskMedium",
                "expedition.riskHigh", "expedition.rewardXp", "expedition.rewardKey",
                "expedition.commanderStatus", "expedition.selectOffer",
                "expedition.offerSelected"):
        assert f'"{key}"' in en, f"{key} missing in en.js (SSOT)"
        assert f'"{key}"' in cs, f"{key} missing in cs.js (mirror)"
