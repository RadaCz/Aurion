"""social_surface_v1's `headline` and `alliance_tease` fields were hardcoded
Czech, same bug class as economy_pressure_v1 (see test_economy_pressure_i18n_v1.py).

game/mvp/social_surface_v1.py build_social_surface() emitted a pre-formatted
Czech sentence in `headline` (4 branches) and in `alliance_tease.headline`/
`.detail`, sent straight to the client. js/attention.js:110
`String(soc.headline||"").trim()` and :119 `escHtml(soc.alliance_tease.headline)`
render it raw with no i18n resolution — an English-default session would see
raw Czech text in the social strip.

Fix: emits `headline_key`+`headline_params` and
`alliance_tease.headline_key`/`.detail_key` alongside English SSOT fallback
text; js/attention.js resolves the key when present, matching the
summary_key/summary_params/fallback pattern already established (Track B,
economy_pressure_v1).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from game.mvp.social_surface_v1 import build_social_surface

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _no_cz_diacritics(s: str) -> bool:
    return not any(ch in s for ch in "áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ")


def _fixture_workdir(tmp_path, *, villages: dict) -> str:
    import json
    wd = tmp_path
    (wd / "villages.json").write_text(json.dumps({"schema": "villages_v0", "villages": villages}), encoding="utf-8")
    (wd / "player_stats.json").write_text(json.dumps({"players": {}}), encoding="utf-8")
    return str(wd)


def test_rank_leader_headline_has_key_and_english_fallback(tmp_path):
    villages = {
        "v1": {"owner_id": "p1", "x": 0, "y": 0, "buildings": {"hq": 5}},
        "v2": {"owner_id": "p2", "x": 1, "y": 0, "buildings": {"hq": 1}},
    }
    wd = _fixture_workdir(tmp_path, villages=villages)
    soc = build_social_surface(wd, player_id="p1", village_id="v1")
    assert soc["rank"] == 1
    assert soc.get("headline_key"), "leader headline missing headline_key"
    assert _no_cz_diacritics(soc["headline"]), f"headline must be English fallback: {soc['headline']!r}"


def test_rank_gap_headline_has_key_and_english_fallback(tmp_path):
    villages = {
        "v1": {"owner_id": "p1", "x": 0, "y": 0, "buildings": {"hq": 1}},
        "v2": {"owner_id": "p2", "x": 1, "y": 0, "buildings": {"hq": 5}},
    }
    wd = _fixture_workdir(tmp_path, villages=villages)
    soc = build_social_surface(wd, player_id="p1", village_id="v1")
    assert soc["rank"] == 2
    assert soc.get("headline_key") == "social.headline.rank"
    assert isinstance(soc.get("headline_params"), dict)
    assert soc["headline_params"].get("rank") == 2
    assert _no_cz_diacritics(soc["headline"]), f"headline must be English fallback: {soc['headline']!r}"


def test_rival_stronger_headline_has_key_and_english_fallback(tmp_path):
    villages = {
        "v1": {"owner_id": "p1", "x": 0, "y": 0, "buildings": {"hq": 1}, "troops": {}, "resources": {}},
        "v2": {"owner_id": "p2", "x": 1, "y": 0, "buildings": {"hq": 1},
               "troops": {"militia": 100}, "resources": {"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000}},
    }
    wd = _fixture_workdir(tmp_path, villages=villages)
    soc = build_social_surface(wd, player_id="p1", village_id="v1")
    assert soc.get("rival_nearby")
    assert soc.get("headline_key") == "social.headline.rivalStronger"
    assert soc["headline_params"].get("player") == "p2"
    assert _no_cz_diacritics(soc["headline"]), f"headline must be English fallback: {soc['headline']!r}"


def test_alliance_tease_has_keys_and_english_fallback(tmp_path):
    villages = {"v1": {"owner_id": "p1", "x": 0, "y": 0, "buildings": {"hq": 1}}}
    wd = _fixture_workdir(tmp_path, villages=villages)
    soc = build_social_surface(wd, player_id="p1", village_id="v1", alliance=None)
    tease = soc.get("alliance_tease")
    assert tease, "alliance_tease missing for a non-allied player"
    assert tease.get("headline_key") == "social.allianceTease.headline"
    assert tease.get("detail_key") == "social.allianceTease.detail"
    assert _no_cz_diacritics(tease["headline"]), f"headline must be English fallback: {tease['headline']!r}"
    assert _no_cz_diacritics(tease["detail"]), f"detail must be English fallback: {tease['detail']!r}"


def test_all_emitted_keys_exist_in_both_locales(tmp_path):
    villages = {
        "v1": {"owner_id": "p1", "x": 0, "y": 0, "buildings": {"hq": 1}, "troops": {}, "resources": {}},
        "v2": {"owner_id": "p2", "x": 1, "y": 0, "buildings": {"hq": 5},
               "troops": {"militia": 100}, "resources": {"wood": 1000, "clay": 1000, "iron": 1000, "food": 1000}},
    }
    wd = _fixture_workdir(tmp_path, villages=villages)
    soc = build_social_surface(wd, player_id="p1", village_id="v1")
    keys = set()
    if soc.get("headline_key"):
        keys.add(soc["headline_key"])
    tease = soc.get("alliance_tease") or {}
    if tease.get("headline_key"):
        keys.add(tease["headline_key"])
    if tease.get("detail_key"):
        keys.add(tease["detail_key"])
    assert keys
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in keys:
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"


def test_frontend_resolves_headline_key_before_using_raw_headline():
    src = _read("js/attention.js")
    assert "soc.headline_key" in src.replace(" ", ""), (
        "attention.js must check soc.headline_key (via t()) before falling "
        "back to the raw soc.headline string"
    )
    assert "alliance_tease.headline_key" in src.replace(" ", "")
