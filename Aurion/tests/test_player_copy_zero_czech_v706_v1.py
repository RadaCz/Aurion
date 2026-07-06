"""v706 — player-facing copy modules must not contain known Czech markers."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

COPY_MODULES = (
    "clients/game_api/last_action_report.py",
    "clients/game_api/player_copy.py",
    "game/mvp/player_feed_v1.py",
    "game/mvp/player_flow_v1.py",
    "game/mvp/session_flow_v1.py",
    "game/mvp/scout_intel_v1.py",
    "game/mvp/retention_hooks_v1.py",
    "game/mvp/quests_v1.py",
    "game/mvp/content_arc_v1.py",
)

CZECH_MARKERS = (
    "První krev",
    "Nájezd odeslán",
    "Stavba ",
    "ubránili se",
    "Ztráty:",
    "Přežilo:",
    "Neznámá vesnice",
    "Pošli průzkumníka",
    "Velitelstvo",
    "Nalezeno:",
    "dokončí za",
    "Průzkumníci",
)

pytestmark = [pytest.mark.contract]


def test_copy_modules_have_no_czech_markers():
    offenders: list[str] = []
    for rel in COPY_MODULES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        for marker in CZECH_MARKERS:
            if marker in text:
                offenders.append(f"{rel}: {marker}")
    assert not offenders, "Czech markers in copy modules:\n" + "\n".join(offenders)


def test_quick_action_summary_english():
    from clients.game_api.player_copy import quick_action_summary

    s, h = quick_action_summary("ATTACK", {})
    assert "Raid" in s or "raid" in s.lower()
    assert "První" not in s and "Nájezd" not in s
    assert h and "Reports" in h


def test_last_action_report_reexports_ssot():
    from clients.game_api import last_action_report as lar
    from clients.game_api import player_copy as pc

    assert lar.quick_action_summary is pc.quick_action_summary
