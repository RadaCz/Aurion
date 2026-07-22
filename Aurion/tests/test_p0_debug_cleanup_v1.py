"""UX P0 — debug clutter out of the player build (behind ?debug=1, not default).

Static source + i18n contracts. Presentation only (aurion_web/), no backend.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_debug_mode_gate_exists_and_is_opt_in():
    src = _read("js/reports.js")
    assert "function debugMode(" in src
    # opt-in via ?debug=1 or localStorage aurion.debug — never on by default
    di = src.index("function debugMode(")
    body = src[di:di + 320]
    assert '"debug"' in body and "aurion.debug" in body


def test_technical_proof_is_debug_only():
    src = _read("js/reports.js")
    pi = src.index("function reportProofHtml(")
    body = src[pi:pi + 180]
    assert "if(!debugMode()) return" in body.replace(" ", "").replace("if(!debugMode())return", "if(!debugMode()) return"), \
        "reportProofHtml must return empty unless debugMode"


def test_rejected_commands_kept_out_of_war_reports():
    reports = _read("js/reports.js")
    rails = _read("js/shell_rails.js")
    assert "function isRejectedFeedItem(" in reports
    assert "isRejectedFeedItem" in reports and "filter(it=>!isRejectedFeedItem(it))" in reports.replace(" ", "")
    assert "isRejectedFeedItem" in rails, "rail activity feed must also drop rejected items"


def test_rail_tick_forensic_is_debug_only():
    rails = _read("js/shell_rails.js")
    # the "· tick N" rail suffix must be gated behind debugMode
    assert "showTick" in rails and "debugMode" in rails


def test_entity_ids_humanized_via_i18n():
    dom = _read("js/dom.js")
    for key in ("entity.village", "entity.npcCamp", "entity.commander"):
        assert key in dom, f"formatDisplayName must localize {key}"
    # no hard-coded English 'Village '/' camp'/'Commander ' as the primary path
    assert 'return "Village "+' not in dom  # replaced by i18n loc()


def test_expedition_route_never_shows_raw_id():
    exp = _read("js/expedition.js")
    assert "function expeditionRouteLabel(" in exp
    assert "expeditionRouteLabel(trav.expedition_key)" in exp
    assert "expeditionRouteLabel(expKey)" in exp
    # the "commander sent" confirmation toast must humanize the route, not leak the
    # raw internal id (e.g. "tutorial_keyrun") — the humanizer sits in the same file.
    exp_ns = exp.replace(" ", "")
    assert 'expedition.sentToast",{key:expeditionRouteLabel(key)}' in exp_ns, \
        "the 'commander sent' toast must humanize the route key, not leak the raw id"
    assert 'expedition.sentToast",{key})' not in exp_ns, \
        "raw {key} must not reach expedition.sentToast"


def test_paused_copy_is_explained_not_raw_tick():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    # the paused chip explains it's a local test; no raw {tick} debug in the chip
    assert '"shell.tickPaused": "⏸ Local test paused"' in en
    assert "{tick}" not in en[en.index('"shell.tickPaused"'):en.index('"shell.tickPaused"') + 60]
    assert "Lokální test" in cs[cs.index('"shell.tickPaused"'):cs.index('"shell.tickPaused"') + 80]


def test_p0_i18n_parity_en_cs():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("entity.village", "entity.npcCamp", "entity.commander",
                "expedition.route.tutorial_keyrun", "expedition.route.ruins_01"):
        assert f'"{key}"' in en, f"en.js missing {key}"
        assert f'"{key}"' in cs, f"cs.js missing {key}"
