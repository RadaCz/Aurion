"""Expedition / dungeon UI v11 — static wiring contracts."""

from __future__ import annotations

from pathlib import Path

from tests.play_client_src import WEB, play_client_bundle, play_html

ROOT = Path(__file__).resolve().parents[1]
EXPEDITION_JS = WEB / "js" / "expedition.js"
PLAY = WEB / "play.html"
WORLD = WEB / "js" / "world.js"
COMBAT = WEB / "js" / "combat.js"
COMMANDS = ROOT / "game" / "mvp" / "commands.py"
STATUS = ROOT / "game" / "mvp" / "status_cli.py"
SPEC = ROOT / "docs" / "product" / "EXPEDITION_DUNGEON_SPEC.md"
TODO = ROOT / "docs" / "product" / "IMPLEMENTATION_TODO_v11.md"
EN = WEB / "i18n" / "en.js"
CS = WEB / "i18n" / "cs.js"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def test_expedition_dungeon_spec_exists():
    assert SPEC.is_file()
    body = _read(SPEC)
    for needle in ("EXPEDITION_SEND", "EXPEDITION_CHOOSE", "DUNGEON_RAID", "dungeon_keys"):
        assert needle in body


def test_implementation_todo_v11_exists_with_exp_ids():
    body = _read(TODO)
    for tid in ("EXP1", "EXP3", "EXP6", "EXP8"):
        assert tid in body


def test_commands_py_has_expedition_command_types():
    body = _read(COMMANDS)
    for ctype in ("EXPEDITION_SEND", "EXPEDITION_START", "EXPEDITION_CHOOSE", "EXPEDITION_CLAIM"):
        assert f'"{ctype}"' in body


def test_expedition_js_exists_and_references_choose():
    js = _read(EXPEDITION_JS)
    for needle in (
        "EXPEDITION_CHOOSE",
        "EXPEDITION_SEND",
        "EXPEDITION_START",
        "EXPEDITION_CLAIM",
        "expedition-modal",
        "expedition-send-btn",
        "expedition-arrival-banner",
        "dungeon-key-hud",
    ):
        assert needle in js
    assert "syncExpeditionsFromStatus" in js
    assert '"active_expeditions"' in _read(STATUS)


def test_play_html_loads_expedition_js():
    html = _read(PLAY)
    assert "js/expedition.js" in html


def test_world_js_wires_expedition_and_dungeon():
    world = _read(WORLD)
    exp = _read(EXPEDITION_JS)
    assert "renderExpeditionSidePanelHtml" in world
    assert "renderDungeonSidePanelHtml" in world
    assert "doDungeonEnter" in exp


def _has_testid(src: str, tid: str) -> bool:
    return f'data-testid="{tid}"' in src or f'dataset.testid="{tid}"' in src


def test_combat_js_has_dungeon_raid_modal():
    combat = _read(COMBAT)
    assert "openDungeonRaidModal" in combat
    assert "DUNGEON_RAID" in combat


def test_expedition_i18n_en_keys():
    en = _read(EN)
    for key in (
        "expedition.sendBtn",
        "expedition.modalTitle",
        "expedition.keyEarnedToast",
        "expedition.enterDungeon",
    ):
        assert key in en


def test_expedition_testids_in_play_shell():
    bundle = play_client_bundle()
    for tid in (
        "expedition-send-btn",
        "expedition-modal",
        "expedition-arrival-banner",
        "dungeon-key-hud",
        "dungeon-enter-btn",
    ):
        assert _has_testid(bundle, tid), f"missing testid {tid}"
