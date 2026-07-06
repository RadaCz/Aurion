"""Pragmatic gate: player-visible JS must not embed raw English UI phrases."""

from __future__ import annotations

import re
from pathlib import Path

from tests.play_client_src import JS_ORDER, WEB, play_client_js

JS_DIR = WEB / "js"

# Obvious English UI literals that should go through t() in render paths.
FORBIDDEN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("train_button", re.compile(r'>\s*Train\s+\+')),
    ("scout_label", re.compile(r'>\s*Scout\s*<')),
    ("wood_resource", re.compile(r'>\s*Wood\s*<')),
    ("barracks_building", re.compile(r'>\s*Barracks\s*<')),
    ("militia_unit", re.compile(r'>\s*Militia\s*<')),
    ("build_verb", re.compile(r'>\s*Build\s+\{')),
    ("insufficient_plain", re.compile(r'"insufficient[_ ]')),
    ("first_blood_en", re.compile(r'First blood')),
    ("hero_xp_en", re.compile(r'hero XP')),
    ("flow_scout_en", re.compile(r'\["Scout","Strike","Loot","Grow"\]')),
]

ALLOW_SUBSTRINGS = (
    "t(",
    "data-testid",
    "data-i18n",
    "reject.",
    "error.",
    "/api/",
    "HTTP ",
    "GET ",
    "POST ",
    "JSON",
    "Victory",
    "Defeat",
    "NPC",
    "Lv ",
    "HP ",
    "ATK ",
    "XP ",
    "tick ",
    "class:",
    "function ",
    "async function",
    "window.",
    "AURION_",
    "militia",
    "archer",
    "barracks",
    "lumberyard",
    "SCOUT",
    "RAID",
    "BUILD",
    "TRAVEL",
    "DUNGEON",
    "HERO_CREATE",
    "beta/start",
    "ok===false",
    "Mid-game",
)


def _js_module_sources() -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for rel in JS_ORDER:
        if not rel.startswith("js/") or rel == "js/i18n.js":
            continue
        path = WEB / rel
        out.append((rel, path.read_text(encoding="utf-8")))
    return out


def _line_allowed(line: str) -> bool:
    stripped = line.strip()
    if not stripped or stripped.startswith("//"):
        return True
    if any(tok in line for tok in ALLOW_SUBSTRINGS):
        return True
    return False


def test_no_obvious_english_ui_literals_in_js_modules():
    offenders: list[str] = []
    for rel, text in _js_module_sources():
        for i, line in enumerate(text.splitlines(), start=1):
            if _line_allowed(line):
                continue
            for label, pat in FORBIDDEN_PATTERNS:
                if pat.search(line):
                    offenders.append(f"{rel}:{i} [{label}] {line.strip()[:120]}")
    assert not offenders, "Raw English UI strings found:\n" + "\n".join(offenders[:20])


def test_default_locale_is_english():
    # C7.2 KROK A: EN is the DEFAULT (unknown/absent locale falls back to EN); CS is opt-in via the
    # switcher / ?lang=cs / localStorage.
    i18n = (WEB / "js" / "i18n.js").read_text(encoding="utf-8")
    assert 'let LOCALE = "en"' in i18n            # default locale
    assert "function getLocale()" in i18n and "function initLocale()" in i18n
    assert "AURION_I18N_EN" in i18n               # EN fallback pack


def test_squad_shared_state_wired():
    bundle = play_client_js()
    assert "selectedSquad" in bundle
    assert 'data-testid="squad-panel"' in bundle or 'dataset.testid="squad-panel"' in bundle
    assert "squad-select-" in bundle
    assert "squad-go-to-map" in bundle
    assert "expeditionMilitia" in bundle


def test_i18n_catalog_has_core_keys():
    en = (WEB / "i18n" / "en.js").read_text(encoding="utf-8")
    for key in (
        "army.train",
        "map.scoutBtn",
        "building.barracks",
        "error.insufficient_resources",
        "army.goToMap",
    ):
        assert f'"{key}"' in en
