"""Travian spine Fáze B — reconnection UI over existing data.

B1: spend recommendations — 2-3 real affordable actions read from
player_flow.available_actions (the exact array building/train buttons already
use for cost/afford). If nothing is affordable, name the cheapest LOCKED spend
action ("save up for X") instead of showing nothing or inventing a number.

B2: "since last time" — the village home reads its own existing
player_feed (recent events) and player_flow.available_actions (recommended,
already priority-ordered by the backend) — no new event types, no new store.

B3: research payoff per node — desc field already existed in tech_v1.json
(NOT research_tree_enhanced_v1.json, which is a different DAO-scoped identity
tree out of PRODUCT_TRUTH scope) but was never projected onto the node the UI
reads; unlocks is a real, derived inverse of the prereq graph. No cost field
is shown for research — it genuinely doesn't exist in this content.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.determinism]

from game.mvp.research_surface_v1 import build_research_surface

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"


def _js(name: str) -> str:
    return (WEB / "js" / name).read_text(encoding="utf-8")


# ---- B3 backend: research_surface_v1 ----

def test_research_node_carries_real_desc_no_fabricated_cost():
    surf = build_research_surface(village_buildings={"research_lab": 1})
    node = next(n for n in surf["tree"] if n["research_key"] == "warfare_1")
    assert node["desc"] == "+1 militia attack in MVP combat model."
    assert "cost" not in node, "research has no resource cost in tech_v1.json — never fabricate one"


def test_research_unlocks_is_real_inverse_of_prereqs():
    surf = build_research_surface(village_buildings={"research_lab": 1})
    by_key = {n["research_key"]: n for n in surf["tree"]}
    for node in surf["tree"]:
        for prereq_key in node["prereqs"]:
            assert node["research_key"] in by_key[prereq_key]["unlocks"], (
                f"{prereq_key} must list {node['research_key']} in unlocks (real inverse of prereqs)")


def test_node_with_no_desc_in_content_gets_empty_string_not_fake_text():
    surf = build_research_surface(village_buildings={"research_lab": 1})
    node = next(n for n in surf["tree"] if n["research_key"] == "industry_2")
    assert node["desc"] == ""


# ---- B1: spend recommendations (frontend, source-level) ----

def test_spend_recs_reads_real_available_actions_not_new_data():
    js = _js("reports.js")
    fn = js.split("function spendRecommendationsHtml", 1)[1].split("\nfunction reportResultCardEl", 1)[0]
    assert "player_flow" in fn and "available_actions" in fn
    assert "a.enabled!==false" in fn.replace(" ", "")


def test_spend_recs_falls_back_to_save_up_when_nothing_affordable():
    js = _js("reports.js")
    fn = js.split("function spendRecommendationsHtml", 1)[1].split("\nfunction reportResultCardEl", 1)[0]
    assert "saveUp" in fn
    assert "enabled===false" in fn.replace(" ", "")


def test_spend_recs_wired_into_main_result_card():
    js = _js("reports.js")
    assert "spendRecommendationsHtml()" in js.split("function reportResultCardEl", 1)[1][:2000]


# ---- B2: "since last time" (frontend, source-level) ----

def test_since_last_time_reads_existing_feed_and_flow_only():
    js = _js("village.js")
    fn = js.split("function villageSinceLastTimeHtml", 1)[1].split("\nwindow.villageSinceLastTimeHtml", 1)[0]
    assert "player_feed" in fn
    assert "player_flow" in fn and "available_actions" in fn


def test_since_last_time_wired_into_village_home():
    js = _js("village.js")
    assert "villageSinceLastTimeHtml()" in js


# ---- i18n parity across all of Fáze B ----

def test_i18n_en_ssot_plus_cs():
    en = (WEB / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (WEB / "i18n" / "cs.js").read_text(encoding="utf-8")
    # v713 owner brief: the recommended-chip row was replaced by one gold Next
    # action, so village.recommendedTitle is retired; the Next label key holds
    # the same "panel copy speaks i18n" intent.
    for key in ('"reports.spendRecs.title"', '"reports.spendRecs.saveUp"',
                '"village.sinceLastTitle"', '"village.welcomeBack.next"',
                '"research.unlocksLabel"', '"research.warfare_1.desc"'):
        assert key in en, f"{key} missing in en.js (SSOT)"
        assert key in cs, f"{key} missing in cs.js (mirror)"
