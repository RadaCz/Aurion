"""Vertical Slice combat v10 — static contracts for tactics + replay wiring."""

from __future__ import annotations

import json
from pathlib import Path

from tests.play_client_src import WEB

ROOT = Path(__file__).resolve().parents[1]
TACTICS = ROOT / "game" / "content" / "battle" / "tactics_v1.json"
COMBAT_JS = WEB / "js" / "combat.js"
PLAY = WEB / "play.html"
WORLD = WEB / "js" / "world.js"
REPORTS = WEB / "js" / "reports.js"
APP = WEB / "js" / "app.js"
QUICK = ROOT / "clients" / "game_api" / "quick_actions_route.py"
SPEC = ROOT / "docs" / "product" / "COMBAT_TACTICS_SPEC.md"
TODO = ROOT / "docs" / "product" / "IMPLEMENTATION_TODO_v10.md"
SCOPE = ROOT / "docs" / "product" / "CURRENT_SCOPE.md"
EN = WEB / "i18n" / "en.js"
CS = WEB / "i18n" / "cs.js"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_tactics_v1_json_exists_and_has_attack_defense_tags():
    raw = json.loads(TACTICS.read_text(encoding="utf-8"))
    # Version >= 1 — Phase 2 sharpened magnitudes bumped to v2 (2026-07-30).
    # The check exists to prove the catalog is authored, not to freeze a
    # specific tuning.
    assert isinstance(raw.get("version"), int) and raw.get("version") >= 1
    tactics = raw.get("tactics")
    assert isinstance(tactics, dict) and tactics
    tags = {str(k): v.get("tags") for k, v in tactics.items() if isinstance(v, dict)}
    assert any("attack" in (t or []) for t in tags.values())
    assert any("defense" in (t or []) for t in tags.values())
    defaults = raw.get("defaults") or {}
    assert defaults.get("attacker") and defaults.get("defender")


def test_combat_js_references_tactic_id_and_replay():
    js = _read(COMBAT_JS)
    for needle in (
        "attacker_tactic",
        "tactic-picker",
        "openReplayViewer",
        "replay-step-list",
        "set_default_defense_tactic",
        "openAttackModal",
    ):
        assert needle in js


def test_play_html_loads_combat_js():
    html = _read(PLAY)
    assert "js/combat.js" in html
    assert "vs-progress-widget" in html or 'id="vsProgressWidget"' in html


def test_world_js_delegates_attack_to_modal():
    world = _read(WORLD)
    assert "openAttackModal" in world


def test_reports_js_has_replay_hook():
    rep = _read(REPORTS)
    assert "reports-replay-hook" in rep
    assert "wireReportsReplayButtons" in rep


def test_app_intercepts_raid_flow_actions():
    app = _read(APP)
    assert "interceptRaidFlowAction" in app


def test_quick_raid_passes_attacker_tactic():
    quick = _read(QUICK)
    assert "attacker_tactic" in quick


def test_combat_i18n_en_keys():
    en = _read(EN)
    for key in ("combat.chooseTactic", "combat.watchReplay", "tactic.AGGRESSIVE_PUSH", "vs.step5", "combat.replayEffectDamage"):
        assert key in en


def test_v10_docs_linked():
    scope = _read(SCOPE)
    assert "VERTICAL_SLICE_1_0" in scope
    assert "COMBAT_TACTICS_SPEC" in scope
    assert _read(SPEC)
    todo = _read(TODO)
    for tid in ("TAC1", "TAC2", "REP1", "VS1"):
        assert tid in todo
