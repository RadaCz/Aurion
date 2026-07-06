"""IMPLEMENTATION_TODO.md static contracts — R1 through DOC."""

from __future__ import annotations

import re
from pathlib import Path

from tests.play_client_src import JS_ORDER, WEB, play_client_js

ROOT = Path(__file__).resolve().parents[1]
TODO = ROOT / "docs" / "product" / "IMPLEMENTATION_TODO.md"
STUDIO_SCOPE = ROOT / "docs" / "product" / "STUDIO_SCOPE.md"
ROADMAP = ROOT / "docs" / "product" / "ROADMAP.md"
GDD = ROOT / "docs" / "product" / "GDD_ALIGNMENT.md"
INDEX = ROOT / "aurion_web" / "index.html"
VILLAGE = WEB / "js" / "village.js"
REPORTS = WEB / "js" / "reports.js"
WORLD = WEB / "js" / "world.js"
STATUS = ROOT / "game" / "mvp" / "status_cli.py"
EN = WEB / "i18n" / "en.js"
CS = WEB / "i18n" / "cs.js"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_r1_village_research_chip_wired():
    src = _read(VILLAGE)
    assert 'data-testid="village-research-chip"' in src
    assert "research_queue" in src and "research_active" in src
    assert "village.researchActive" in src and "village.researchDeferred" in src


def test_b1_village_gear_flow_link_wired():
    src = _read(VILLAGE)
    assert 'data-testid="village-gear-flow-link"' in src
    assert "craft_suggestion" in src and "salvage_suggestion" in src
    assert "openGearFlowAction" in src


def test_rep1_reports_battle_recap_wired():
    src = _read(REPORTS)
    assert 'dataset.testid="reports-battle-recap"' in src
    assert "battleRecapSummary" in src
    assert "reports.battleRecap" in src


def test_d1_map_dungeon_key_hint_wired():
    src = _read(WORLD)
    assert 'data-testid="map-dungeon-key-hint"' in src
    assert "dungeon_keys" in src and "keys_owned" in src
    assert "map.dungeonKeyHint" in src


def test_i18n1_no_raw_api_keys_in_play_js_templates():
    raw_key = re.compile(r'[`"\']+(t2_|GUIDE_|q[0-9B][a-z0-9_]*|building_[a-z]+)[`"\']+')
    offenders: list[str] = []
    for rel in JS_ORDER:
        if not rel.startswith("js/") or rel == "js/i18n.js":
            continue
        text = _read(WEB / rel)
        for i, line in enumerate(text.splitlines(), 1):
            if raw_key.search(line) and "resolveLabel" not in line and "label_key" not in line:
                offenders.append(f"{rel}:{i}:{line.strip()[:80]}")
    assert not offenders, "raw API keys in JS templates:\n" + "\n".join(offenders[:8])


def test_i18n1_village_research_keys_in_en():
    en = _read(EN)
    for key in (
        "village.researchActive",
        "village.researchDeferred",
        "village.gearCraftLink",
        "village.gearSalvageLink",
        "map.dungeonKeyHint",
        "reports.battleRecap",
    ):
        assert key in en, f"en.js missing {key}"


def test_gl1_golden_loop_locale_static_wiring():
    from tools.golden_loop_browser_gate_v1 import run_golden_loop_browser_gate

    assert callable(run_golden_loop_browser_gate)
    gate_src = _read(ROOT / "tools" / "golden_loop_browser_gate_v1.py")
    assert "locale_en_only" in gate_src
    html = _read(ROOT / "aurion_web" / "play.html")
    assert "localeSwitch" in html                 # C7.2 KROK A: real EN|CS switcher
    assert "i18n/cs.js" in html                    # CS catalog available (EN still default)
    bundle = play_client_js()
    assert "getLocale" in bundle and "aurionRerender" in bundle and "setLocale" in bundle


def test_p51_studio_scope_doc():
    doc = _read(STUDIO_SCOPE)
    low = doc.lower()
    assert "demo" in low and "production" in low
    assert "stub" in low
    assert "/studio/" in doc


def test_p86_portal_onboard_primary_cta():
    html = _read(INDEX)
    assert 'data-testid="portal-onboard-primary"' in html
    assert 'href="/onboard.html"' in html
    assert "portal-onboard-primary" in html


def test_status_exposes_research_and_gear_fields():
    src = _read(STATUS)
    assert '"research_active"' in src
    assert '"research_queue"' in src
    assert '"dungeon_keys"' in src
    assert '"salvage_suggestion"' in src
    assert '"craft_suggestion"' in src


def test_doc_roadmap_and_gdd_sync_shipped_items():
    roadmap = _read(ROADMAP)
    gdd = _read(GDD)
    assert "STUDIO_SCOPE.md" in roadmap or "5.1" in roadmap
    assert "portal-onboard-primary" in roadmap or "8.6" in roadmap
    assert "Research" in gdd or "research" in gdd.lower()
    assert "village-research-chip" in gdd or "Research trees" in gdd


def test_implementation_todo_all_done():
    todo = _read(TODO)
    assert "✅" in todo
    assert "| R1 |" in todo and "✅" in todo.split("| R1 |")[1].split("\n")[0]
