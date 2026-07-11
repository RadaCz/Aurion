"""midgame_surface_v1 emitted hardcoded Czech chip label/hint text, same bug
class as economy_pressure_v1/social_surface_v1/governance_surface_v1/
alliance_season_surface_v1 (this session).

js/attention.js already resolves chip labels via resolveLabel(c) (checks
c.label_key) — c.hint was rendered raw (escHtml(c.hint)) with no i18n
resolution. The dungeon_rumor chip (pinned:true) is currently filtered out
of every consumer and not rendered anywhere — fixed anyway for consistency
since it's the same function, but it's not a live reachability issue today.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from game.mvp.midgame_surface_v1 import build_midgame_surface

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _fn_body(src: str, header: str) -> str:
    i = src.index(header)
    start = src.index("{", i)
    depth = 0
    for j in range(start, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return src[start : j + 1]
    raise AssertionError(f"unbalanced braces after {header!r}")


def _no_cz_diacritics(s: str) -> bool:
    return not any(ch in s for ch in "áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ")


def _chip(doc, cid):
    return next(c for c in doc["chips"] if c["id"] == cid)


def test_dungeon_rumor_hint_has_key_and_english_fallback():
    doc = build_midgame_surface(
        content_arc={"act": 1},
        player_feed=[{"kind": "SCOUT_RESULT", "summary": "Scouted"}],
        dungeon_suggestion={"x": 2, "y": 3},
    )
    chip = _chip(doc, "dungeon_rumor")
    assert chip.get("hint_key"), "dungeon_rumor missing hint_key"
    assert _no_cz_diacritics(chip["hint"]), f"hint must be English fallback: {chip['hint']!r}"


def test_market_chip_trade_hint_has_key_and_params():
    doc = build_midgame_surface(
        content_arc={"act": 2},
        player_feed=[],
        market_suggestion={"npc_give": {"clay": 30}, "npc_want": {"wood": 50}},
    )
    chip = _chip(doc, "market_npc")
    assert chip.get("label_key"), "market_npc missing label_key"
    assert chip.get("hint_key") == "midgame.marketTradeHint"
    assert chip["hint_params"].get("give") and chip["hint_params"].get("get")
    assert _no_cz_diacritics(chip["hint"]), f"hint must be English fallback: {chip['hint']!r}"


def test_salvage_craft_chips_have_keys_and_english_fallback():
    doc = build_midgame_surface(
        content_arc={"act": 3},
        salvage_suggestion={"available": True},
        craft_suggestion={"available": True},
    )
    sal = _chip(doc, "salvage_tease")
    craft = _chip(doc, "craft_tease")
    assert sal.get("label_key") and sal.get("hint_key")
    assert craft.get("label_key") and craft.get("hint_key")
    for chip in (sal, craft):
        assert _no_cz_diacritics(chip["label"]), f"label must be English fallback: {chip['label']!r}"
        assert _no_cz_diacritics(chip["hint"]), f"hint must be English fallback: {chip['hint']!r}"


def test_all_emitted_keys_exist_in_both_locales():
    doc = build_midgame_surface(
        content_arc={"act": 3},
        player_feed=[{"kind": "SCOUT_RESULT", "summary": "Scouted"}],
        dungeon_suggestion={"x": 2, "y": 3},
        market_suggestion={"npc_give": {"clay": 30}, "npc_want": {"wood": 50}},
        salvage_suggestion={},
        craft_suggestion={},
    )
    keys = set()
    for c in doc["chips"]:
        if c.get("label_key"):
            keys.add(c["label_key"])
        if c.get("hint_key"):
            keys.add(c["hint_key"])
    assert keys
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in keys:
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"


def test_frontend_resolves_hint_key_before_using_raw_hint():
    src = _read("js/attention.js")
    body = _fn_body(src, "function renderMidgameSurface()").replace(" ", "")
    assert "c.hint_key" in body, (
        "attention.js's midgame strip must check c.hint_key (via t()) "
        "before falling back to the raw c.hint string"
    )
