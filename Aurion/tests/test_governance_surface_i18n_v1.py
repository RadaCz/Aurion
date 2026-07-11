"""governance_surface_v1 emitted hardcoded Czech chip/headline text, same bug
class as economy_pressure_v1 and social_surface_v1 (see the sibling
test_*_i18n_v1.py files this session).

js/attention.js already resolves chip labels via resolveLabel(c) (checks
c.label_key) — but c.hint and the surface's own `headline` were rendered
raw (escHtml(c.hint), escHtml(gv.headline)) with no i18n resolution.
Reachable through normal play (Act III is reached via 5+ tiles claimed,
4+ raids won, or a cleared dungeon — see content_arc_v1._resolve_act).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from game.mvp.governance_surface_v1 import build_governance_surface

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def _no_cz_diacritics(s: str) -> bool:
    return not any(ch in s for ch in "áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ")


def test_dao_tease_chip_has_label_key_and_hint_key():
    g = build_governance_surface(content_arc={"act": 3}, dao_proposals_count=0)
    chip = next(c for c in g["chips"] if c["id"] == "dao_tease")
    assert chip.get("label_key"), "dao_tease chip missing label_key"
    assert chip.get("hint_key"), "dao_tease chip missing hint_key"
    assert _no_cz_diacritics(chip["label"]), f"label must be English fallback: {chip['label']!r}"
    assert _no_cz_diacritics(chip["hint"]), f"hint must be English fallback: {chip['hint']!r}"


def test_dao_proposals_chip_hint_has_key_and_params():
    g = build_governance_surface(content_arc={"act": 3}, dao_proposals_count=2)
    chip = next(c for c in g["chips"] if c["id"] == "dao_proposals")
    assert chip.get("hint_key") == "governance.daoProposalsHint"
    assert chip.get("hint_params", {}).get("n") == 2
    assert _no_cz_diacritics(chip["hint"]), f"hint must be English fallback: {chip['hint']!r}"


def test_pvp_experiment_chip_has_label_key_and_hint_key(monkeypatch):
    monkeypatch.setenv("AURION_PVP_EXPERIMENT", "1")
    g = build_governance_surface(content_arc={"act": 3}, dao_proposals_count=0)
    chip = next(c for c in g["chips"] if c["id"] == "pvp_experiment")
    assert chip.get("label_key"), "pvp_experiment chip missing label_key"
    assert chip.get("hint_key"), "pvp_experiment chip missing hint_key"
    assert _no_cz_diacritics(chip["hint"]), f"hint must be English fallback: {chip['hint']!r}"


def test_act3_headline_has_key_and_english_fallback():
    g = build_governance_surface(content_arc={"act": 3}, dao_proposals_count=1)
    assert g.get("headline_key") == "governance.act3Headline"
    assert _no_cz_diacritics(g["headline"]), f"headline must be English fallback: {g['headline']!r}"


def test_all_emitted_keys_exist_in_both_locales(monkeypatch):
    monkeypatch.setenv("AURION_PVP_EXPERIMENT", "1")
    g = build_governance_surface(content_arc={"act": 3}, dao_proposals_count=2)
    keys = set()
    if g.get("headline_key"):
        keys.add(g["headline_key"])
    for c in g["chips"]:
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


def test_frontend_resolves_hint_key_and_headline_key():
    src = _read("js/attention.js")
    body = src.replace(" ", "")
    assert "c.hint_key" in body, (
        "attention.js must check c.hint_key (via t()) before falling back "
        "to the raw c.hint string"
    )
    assert "gv.headline_key" in body, (
        "attention.js must check gv.headline_key (via t()) before falling "
        "back to the raw gv.headline string"
    )
