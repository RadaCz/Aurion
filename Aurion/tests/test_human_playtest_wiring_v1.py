"""HUMAN_PLAYTEST_15MIN_V669 — static playtest checklist testid wiring."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import WEB, play_client_bundle, play_client_js

ROOT = Path(__file__).resolve().parents[1]
PLAY_HTML = WEB / "play.html"
INDEX = ROOT / "aurion_web" / "index.html"
PLAYTEST = ROOT / "reports" / "playtests" / "HUMAN_PLAYTEST_15MIN_V669.md"
PLAYTEST_V706 = ROOT / "reports" / "playtests" / "HUMAN_PLAYTEST_v706_TCF8_EN.md"

# Surfaces from v669 checklist + IMPLEMENTATION_TODO v2 HP1/ALL1 (play shell only)
PLAY_SHELL_TESTIDS = (
    "faction-badge",
    "alliance-badge",
    "retention-strip",
    "retention-daily-card",
    "social-strip",
    "act-badge",
    "season-compact-strip",
    "mafia-rail-section",
    "attention-primary-cta",
    "build-queue-item",
    "march-rail-item",
    "reports-new-badge",
    "reports-battle-recap",
    "reports-empty-cta",
    "village-research-chip",
    "village-gear-flow-link",
    "map-dungeon-key-hint",
)


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def _has_testid(src: str, tid: str) -> bool:
    return (
        f'data-testid="{tid}"' in src
        or f'dataset.testid="{tid}"' in src
    )


def test_playtest_doc_exists_v1() -> None:
    assert PLAYTEST.is_file()
    assert PLAYTEST_V706.is_file()


def test_playtest_checklist_testids_in_play_shell_v1() -> None:
    html = _read(PLAY_HTML)
    bundle = play_client_bundle()
    combined = html + "\n" + bundle
    missing = [tid for tid in PLAY_SHELL_TESTIDS if not _has_testid(combined, tid)]
    assert not missing, f"missing playtest testids: {missing}"


def test_playtest_army_and_reports_wiring_v1() -> None:
    js = play_client_js()
    assert "army-hero-gear" in js or "hero-spell" in js
    assert "detectCombatLootToast" in js
    assert "aurion.last_loast_toast_id" in js
    assert "formatLootChips" in js


def test_playtest_portal_studio_templates_cta_v1() -> None:
    src = _read(INDEX)
    assert 'data-testid="portal-studio-templates"' in src
    assert 'data-testid="portal-built-on-engine"' in src
    assert 'href="/studio/"' in src


def test_playtest_game_studio_cta_wiring_v1() -> None:
    html = _read(PLAY_HTML)
    js = play_client_js()
    assert 'data-testid="game-studio-cta"' in html
    assert "updateStudioCtaVisibility" in js
