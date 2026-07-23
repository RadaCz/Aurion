"""The dungeon/raid resolution toasts in world.js must be i18n, not raw literals.

Regression: world.js fired `toast("⚔️ — Reporty")` — a hardcoded Czech word shown even in
EN sessions — plus bare "emoji (x,y)" coordinate toasts with no verb. Route them through
i18n keys (EN SSOT + CS mirror) so an English player never sees a stray Czech string and the
toasts read as sentences.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_world_resolution_toasts_use_i18n_not_raw_literals():
    src = _read("js/world.js")
    # The exact Czech literal that leaked into EN sessions must be gone.
    assert '"⚔️ — Reporty"' not in src, "raw Czech toast literal must be replaced by an i18n key"
    # The resolution toasts must call t() with the new keys.
    for key in ("combat.raidResolvedSeeReports", "combat.raidResolvedAt",
                "combat.dungeonRoomWonAt", "combat.dungeonRoomLostAt"):
        assert f'"{key}"' in src, f"world.js must render {key} via t()"
    # No bare "emoji (x,y)" coordinate toast should remain in this file.
    assert not re.search(r'toast\("[⚔️🏆💀][^"]*\("\+x\+","\+y', src), \
        "bare emoji+coordinate toast literals must be i18n keys"


def test_new_combat_toast_keys_exist_in_both_locales():
    en = _read("i18n/en.js")
    cs = _read("i18n/cs.js")
    for key in ("combat.raidResolvedSeeReports", "combat.raidResolvedAt",
                "combat.dungeonRoomWonAt", "combat.dungeonRoomLostAt"):
        assert f'"{key}"' in en, f"{key} missing from en.js (EN SSOT)"
        assert f'"{key}"' in cs, f"{key} missing from cs.js (CS mirror)"
