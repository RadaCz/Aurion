"""Player-copy guard — UI audit P0 (2026-07-09).

Players must never see prototype/forensic copy: "Magic: deferred" chips,
"(V1)"/"(V3)" phase markers in i18n values, or glued raid-modal labels
("Mission statusReady to raid"). Each ban below encodes one audit finding.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"
# Canonical catalogs first; the legacy flat catalogs still ship, keep them clean too.
LOCALE_FILES = (
    WEB / "i18n" / "en.js",
    WEB / "i18n" / "cs.js",
    WEB / "en.js",
    WEB / "cs.js",
)
_PAIR_RE = re.compile(r'"([a-zA-Z0-9_.]+)"\s*:\s*"((?:[^"\\]|\\.)*)"')
# "odloženo" == Czech for "deferred"; escaped so copy-module Czech scans stay clean.
_DEFERRED_WORDS = ("deferred", "odloženo")
_PHASE_MARKER_RE = re.compile(r"\(V\d+\)")


def _values(path: Path) -> dict:
    assert path.is_file(), f"missing {path}"
    return dict(_PAIR_RE.findall(path.read_text(encoding="utf-8")))


def test_no_phase_markers_in_i18n_values():
    for path in LOCALE_FILES:
        bad = {k: v for k, v in _values(path).items() if _PHASE_MARKER_RE.search(v)}
        assert not bad, f"{path.name}: '(V1)'-style phase markers leak to players: {bad}"


def test_no_visible_deferred_copy_in_i18n_values():
    for path in LOCALE_FILES:
        bad = {
            k: v
            for k, v in _values(path).items()
            if any(w in v.lower() for w in _DEFERRED_WORDS)
        }
        assert not bad, f"{path.name}: 'deferred' copy leaks to players: {bad}"


def test_magic_deferred_chip_hidden_until_magic_ships():
    army = (WEB / "js" / "army.js").read_text(encoding="utf-8")
    assert "army.magicDeferred" not in army, "magic chip must stay hidden until magic gameplay exists"
    assert "hero-magic-deferred" not in army


def test_launch_raid_summary_rows_have_label_separator():
    combat = (WEB / "js" / "combat.js").read_text(encoding="utf-8")
    for key in (
        "combat.missionReadiness",
        "combat.travelTime",
        "combat.recommendedTroops",
        "combat.expectedLosses",
    ):
        assert f'${{t("{key}")}}: </span>' in combat, (
            f"raid summary row for {key} must render 'label: value', not glued label+value"
        )


def test_travel_time_uses_singular_tick():
    combat = (WEB / "js" / "combat.js").read_text(encoding="utf-8")
    assert 't("common.tick",' in combat, "travel time must render '1 tick', not '1 ticks'"
    for fname in ("en.js", "cs.js"):
        keys = _values(WEB / "i18n" / fname)
        assert "common.tick" in keys, f"i18n/{fname} missing 'common.tick' singular key"
